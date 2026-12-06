"""Workload scheduler: placement, reassignment, shedding hooks (SG-13, SG-14, SG-16).

A task starts only if AdmissionController says ADMIT. Exclusive ownership is a lease with a fencing token; a task whose
owner went silent is reassigned only after that lease EXPIRED. Dependencies must be RUNNING/DONE before a dependant
starts; a dependant is stopped when its dependency stops. Automatic migration after failures goes through the cascade
guard, a per-task circuit breaker, exponential backoff and a bounded attempt count."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from mission_management.task_model import DEFERRED, DONE, MIGRATING, REJECTED, RUNNING, SHED, Task
from .admission_control import ADMIT, DEFER, REJECT, AdmissionController, Decision
from .dependency_graph import DependencyGraph
from .lease_fencing import LeaseTable
from .policy_audit import PolicyAudit
from .resource_registry import ResourceRegistry
from .retry_circuit_breaker import BreakerRegistry, backoff_s
from .task_priority import PriorityPolicy


@dataclass
class SchedStats:
    placed: int = 0
    migrated: int = 0
    shed: int = 0
    deferred: int = 0
    rejected: int = 0
    migration_blocked: int = 0
    breaker_blocked: int = 0
    stale_token_rejected: int = 0


class WorkloadScheduler:
    def __init__(self, registry: ResourceRegistry, admission: AdmissionController, audit: PolicyAudit,
                 policy: PriorityPolicy, leases: Optional[LeaseTable] = None, breakers: Optional[BreakerRegistry] = None,
                 lease_ttl_s: float = 60.0, max_attempts: int = 5):
        self.reg = registry
        self.adm = admission
        self.audit = audit
        self.policy = policy
        self.leases = leases or LeaseTable()
        self.breakers = breakers or BreakerRegistry(audit.log)
        self.deps = DependencyGraph()
        self.tasks: Dict[str, Task] = {}
        self.retry_at: Dict[str, float] = {}
        self.lease_ttl = lease_ttl_s
        self.max_attempts = max_attempts
        self.cascade = None
        self.degradation = None
        self.stats = SchedStats()

    def submit(self, task: Task, now: float) -> Task:
        self.tasks[task.task_id] = task
        self.deps.add(task.task_id, task.depends_on)
        task.note(now, "submitted")
        return task

    def _deps_ready(self, task: Task) -> bool:
        for d in task.depends_on:
            dt = self.tasks.get(d)
            if dt is None or dt.state not in (RUNNING, DONE):
                return False
        return True

    def _candidates(self, task: Task, exclude: Set[str]) -> List[str]:
        if task.pinned_node:
            return [task.pinned_node] if task.pinned_node not in exclude else []
        nodes = [n for n in self.reg.nodes(("ACTIVE",)) if n not in exclude]

        def score(n: str):
            rs = self.reg.state[n]
            used = sum(a.cpu for a in self.reg.allocs(n))
            return (-(rs.cpu_total - used) / rs.cpu_total - rs.soc(), n)
        return sorted(nodes, key=score)

    def place(self, task: Task, now: float, exclude: Optional[Set[str]] = None, allow_shed: bool = True) -> Decision:
        exclude = exclude or set()
        if not self._deps_ready(task):
            task.state = DEFERRED
            task.note(now, "blocked_by_dependency")
            self.retry_at[task.task_id] = now + 10.0
            self.stats.deferred += 1
            return Decision(DEFER, "-", task.task_id, ["dependency_not_running"], now + 10.0)
        best_defer: Optional[Decision] = None
        decisions: List[Decision] = []
        for n in self._candidates(task, exclude):
            d = self.adm.evaluate(task, n, now)
            decisions.append(d)
            if d.verdict == ADMIT:
                return self._start(task, n, now)
            if d.verdict == DEFER and (best_defer is None or (d.retry_at or 1e18) < (best_defer.retry_at or 1e18)):
                best_defer = d
        if allow_shed and self.degradation is not None and task.priority in ("CRITICAL", "HIGH"):
            placed = self.degradation.make_room(task, now, exclude)
            if placed is not None:
                return placed
        if best_defer is not None:
            task.state = DEFERRED
            self.retry_at[task.task_id] = best_defer.retry_at or now + 30.0
            task.note(now, "deferred:" + ",".join(best_defer.reasons))
            self.stats.deferred += 1
            return best_defer
        task.state = REJECTED
        task.note(now, "rejected")
        self.stats.rejected += 1
        reasons = sorted({r for d in decisions for r in d.reasons}) or ["no_candidate_node"]
        return Decision(REJECT, "-", task.task_id, reasons)

    def _start(self, task: Task, node: str, now: float) -> Decision:
        lease = self.leases.acquire(task.task_id, node, now, self.lease_ttl)
        if lease is None:
            task.state = DEFERRED
            self.retry_at[task.task_id] = now + 10.0
            self.audit.decision("lease_conflict", "SG-16", task=task.task_id, node=node)
            return Decision(DEFER, node, task.task_id, ["lease_held_elsewhere"], now + 10.0)
        ok, why = self.leases.validate(task.task_id, lease.token)
        assert ok, why
        self.adm.commit(task, node, now)
        task.state, task.owner, task.token = RUNNING, node, lease.token
        task.note(now, f"running@{node}#{lease.token}")
        self.stats.placed += 1
        self.audit.decision("placement", "SG-13", task=task.task_id, node=node, token=lease.token, prio=task.priority)
        return Decision(ADMIT, node, task.task_id)

    def step(self, now: float, alive_nodes: Optional[Set[str]] = None) -> None:
        """alive_nodes: nodes able to renew leases. Default: nodes the registry says are serving."""
        for tid in self.reg.expire_finished(now):
            t = self.tasks.get(tid)
            if t and t.state == RUNNING:
                t.state = DONE
                t.note(now, "done")
                self.leases.release(tid, t.owner, t.token)
        if alive_nodes is None:
            alive_nodes = set(self.reg.nodes(("ACTIVE", "PROBATION")))
        for t in self.tasks.values():
            if t.state == RUNNING and t.owner in alive_nodes:
                self.leases.renew(t.task_id, t.owner, t.token, now, self.lease_ttl)
        self._enforce_dependencies(now)
        for tid, when in sorted(self.retry_at.items()):
            t = self.tasks[tid]
            if t.state == DEFERRED and when <= now:
                del self.retry_at[tid]
                self.place(t, now)

    def _enforce_dependencies(self, now: float) -> None:
        changed = True
        while changed:
            changed = False
            for t in self.tasks.values():
                if t.state == RUNNING and not self._deps_ready(t):
                    self.stop(t, now, "dependency_stopped", DEFERRED)
                    self.retry_at[t.task_id] = now + 10.0
                    changed = True

    def stop(self, task: Task, now: float, why: str, new_state: str) -> None:
        if task.owner and task.task_id in self.reg.running.get(task.owner, {}):
            del self.reg.running[task.owner][task.task_id]
        if task.owner:
            self.leases.release(task.task_id, task.owner, task.token)
        task.state = new_state
        task.note(now, f"stopped:{why}")
        self.audit.decision("stop", "SG-14", task=task.task_id, node=task.owner, why=why, state=new_state)
        task.owner = None

    def shed(self, task: Task, now: float, why: str) -> None:
        self.stop(task, now, why, SHED)
        self.stats.shed += 1
        self.audit.decision("shed", "SG-14", task=task.task_id, prio=task.priority, why=why)

    def reassign_from(self, node: str, now: float, only_expired: bool = True) -> List[Task]:
        """Move tasks off ``node``. With only_expired a task whose lease is still live is left alone (the owner may
        be alive on the other side of a partition)."""
        victims = [t for t in self.tasks.values() if t.owner == node and t.state == RUNNING]
        victims.sort(key=lambda t: (self.policy.rank(t.priority), t.task_id))
        moved: List[Task] = []
        for t in victims:
            if only_expired and self.leases.holder(t.task_id, now) is not None:
                continue
            if self.cascade is not None:
                ok, why = self.cascade.allow_migration(t, now)
                if not ok:
                    self.stats.migration_blocked += 1
                    self._park(t, now, f"migration_blocked:{why}")
                    continue
            br = self.breakers.get(f"task:{t.task_id}")
            if not br.allow(now):
                self.stats.breaker_blocked += 1
                self._park(t, now, "breaker_open")
                continue
            if t.attempts >= self.max_attempts:
                self.stop(t, now, "max_attempts", REJECTED)
                self.stats.rejected += 1
                continue
            t.attempts += 1
            old_owner = t.owner
            self.reg.running.get(node, {}).pop(t.task_id, None)
            t.state = MIGRATING
            t.owner = None
            d = self.place(t, now, exclude={node})
            if d.verdict == ADMIT:
                br.success(now)
                self.stats.migrated += 1
                moved.append(t)
                self.audit.decision("migration", "SG-13", task=t.task_id, frm=old_owner, to=t.owner, token=t.token)
            else:
                br.failure(now)
                self.retry_at[t.task_id] = max(self.retry_at.get(t.task_id, 0.0), now + backoff_s(t.attempts))
        return moved

    def _park(self, t: Task, now: float, why: str) -> None:
        if t.owner:
            self.reg.running.get(t.owner, {}).pop(t.task_id, None)
        t.state = DEFERRED
        t.owner = None
        self.retry_at[t.task_id] = now + backoff_s(max(t.attempts, 1))
        t.note(now, why)

    def by_state(self) -> Dict[str, int]:
        out: Dict[str, int] = {}
        for t in self.tasks.values():
            out[t.state] = out.get(t.state, 0) + 1
        return out

    def running_on(self, node: str) -> List[Task]:
        return [t for t in self.tasks.values() if t.owner == node and t.state == RUNNING]

    def stale_action(self, task_id: str, token: int) -> bool:
        """A node claims to act on a task with ``token``: resource-side fencing check."""
        ok, _ = self.leases.validate(task_id, token)
        if not ok:
            self.stats.stale_token_rejected += 1
            self.audit.decision("stale_token_rejected", "SG-16", task=task_id, token=token)
        return ok
