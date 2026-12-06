"""Admission control: the single gate every workload must pass (SG-02, SG-04..SG-08).

ADMIT all checks pass. DEFER a transient limit blocks it (eclipse, thermal soak, busy CPU, stale data) and
``retry_at`` says when re-evaluation is worthwhile. REJECT a permanent limit blocks it on this node (capability,
permission, infeasible power/thermal, missed deadline). Every decision is audited with ALL failing reasons."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from mission_management.task_model import Task
from . import communications_budget, compute_budget, payload_budget, power_budget, storage_budget, thermal_budget
from .policy_audit import PolicyAudit
from .resource_registry import ResourceRegistry
from .resource_state import Allocation
from .task_priority import PriorityPolicy

ADMIT, DEFER, REJECT = "ADMIT", "DEFER", "REJECT"


@dataclass
class Decision:
    verdict: str
    node: str
    task_id: str
    reasons: List[str] = field(default_factory=list)
    retry_at: Optional[float] = None
    metrics: Dict[str, float] = field(default_factory=dict)


class AdmissionController:
    def __init__(self, registry: ResourceRegistry, policy: PriorityPolicy, audit: PolicyAudit, min_confidence: float = 0.5):
        self.reg = registry
        self.policy = policy
        self.audit = audit
        self.min_conf = min_confidence

    def evaluate(self, task: Task, node: str, now: float, geometry_ok: Optional[bool] = None,
                 ignore_allocs: Optional[set] = None, record: bool = True) -> Decision:
        rs = self.reg.state[node]
        cp = self.policy.of(task.priority)
        running = [a for a in self.reg.allocs(node) if not (ignore_allocs and a.task_id in ignore_allocs)]
        d = Decision(ADMIT, node, task.task_id)
        permanent: List[str] = []
        transient: List[str] = []
        retry: List[float] = []

        if self.reg.status.get(node) != "ACTIVE":
            permanent.append(f"node_not_{self.reg.status.get(node, 'known').lower()}")
        conf = rs.confidence(now)
        d.metrics["confidence"] = conf
        if conf < self.min_conf and task.priority != "CRITICAL":
            transient.append("stale_resource_state")
            retry.append(now + 5.0)
        if not rs.healthy:
            permanent.append("node_unhealthy")
        ok, why = payload_budget.check(rs, task.payload_caps, task.permissions, geometry_ok)
        if not ok:
            permanent.append(why)
        if task.deadline is not None and now + task.duration_s > task.deadline:
            permanent.append("deadline_unmeetable")

        # --- power (SG-04)
        min_soc, _ = power_budget.project_soc(rs, running, task.power_w, now, task.duration_s)
        d.metrics["min_soc"] = min_soc
        need = max(cp.min_soc, self.policy.hard_soc_floor)
        if min_soc < need:
            sunlit_gen = rs.solar_w - rs.base_load_w - sum(a.power_w for a in running) - task.power_w
            if sunlit_gen < 0 and (not rs.eclipses or rs.soc() < need):
                permanent.append("power_infeasible")
            else:
                transient.append("power_reserve_violation")
                retry.append(power_budget.next_sunlit_time(rs, now) + 60.0)

        # --- thermal (SG-05)
        t_peak = thermal_budget.peak_temp(rs, running, task.heat_w, now, task.duration_s)
        d.metrics["temp_peak_c"] = t_peak
        limit = rs.temp_limit_c - cp.thermal_margin_c
        if t_peak > limit:
            heat = rs.base_load_w * 0.8 + sum(a.heat_w for a in running) + task.heat_w
            if thermal_budget.steady_state(rs, heat) > limit:
                # would exceed the limit at steady state: only finishing other tasks can help; with nothing else
                # running it can never fit on this node
                (transient if running else permanent).append("thermal_limit" if running else "thermal_infeasible")
                retry.append(self._next_free(running, now))
            else:
                transient.append("thermal_limit")
                wait = thermal_budget.time_to_cool(rs, heat, limit)
                retry.append(now + (wait if wait != float("inf") else rs.thermal_tau_s * 0.5))

        # --- compute / memory / storage (SG-06)
        cpu_free, mem_free = compute_budget.available(rs, running, cp.resource_fraction)
        d.metrics["cpu_free"] = cpu_free
        if task.cpu > rs.cpu_total * cp.resource_fraction or task.mem_mb > rs.mem_total_mb * cp.resource_fraction:
            permanent.append("exceeds_node_compute")
        elif task.cpu > cpu_free or task.mem_mb > mem_free:
            transient.append("compute_busy")
            retry.append(self._next_free(running, now))
        st_free = storage_budget.available(rs, running, cp.resource_fraction)
        if task.storage_mb > st_free:
            (permanent if task.storage_mb > rs.storage_total_mb * cp.resource_fraction else transient).append("storage_full")
            retry.append(self._next_free(running, now))

        # --- communications (SG-07)
        if task.bw_bps > 0:
            hr = communications_budget.headroom(rs, running, task.priority, task.link)
            d.metrics["bw_headroom"] = hr
            if task.bw_bps > hr:
                transient.append("bandwidth_budget")
                retry.append(self._next_free(running, now))

        if permanent:
            d.verdict, d.reasons = REJECT, permanent + transient
        elif transient:
            d.verdict, d.reasons = DEFER, transient
            d.retry_at = min(retry) if retry else now + 30.0
        if record:
            self.audit.decision("admission", "SG-02", task=task.task_id, node=node, prio=task.priority,
                                verdict=d.verdict, reasons=d.reasons, retry_at=d.retry_at,
                                **{k: round(v, 4) for k, v in d.metrics.items()})
        return d

    @staticmethod
    def _next_free(running: List[Allocation], now: float) -> float:
        ends = [a.started + a.duration_s for a in running if a.started + a.duration_s > now]
        return min(ends) if ends else now + 30.0

    def commit(self, task: Task, node: str, now: float) -> Allocation:
        a = Allocation(task.task_id, task.power_w, task.heat_w, task.cpu, task.mem_mb, task.storage_mb,
                       task.bw_bps, task.priority, now, task.duration_s)
        self.reg.running[node][task.task_id] = a
        return a
