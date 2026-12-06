"""Glue between the mesh simulation and Space Grid OS, plus a blind-failover baseline.

ResourceBridge : mesh failure-detector verdicts -> Space Grid OS fault/recovery calls; supplies the set of nodes that
                 can still renew leases; reports health of probation nodes for staged rejoin.
NaiveFailover  : deliberately unprotected baseline (reassign everything at once, no admission, no breaker, no
                 shedding; a node whose CPU demand exceeds capacity crashes). Exists only to measure what cascade
                 protection buys (benchmarks, SG-12 evidence)."""
from __future__ import annotations

from typing import Dict, List, Set

from mission_management.task_model import Task


class ResourceBridge:
    def __init__(self, constellation, grid, observer: str):
        self.c = constellation
        self.grid = grid
        self.observer = observer

    def alive_set(self) -> Set[str]:
        o = self.c.nodes[self.observer]
        return {n for n in self.grid.registry.state if n == self.observer or o.verdicts.get(n, "ALIVE") == "ALIVE"}

    def step(self) -> None:
        now = self.c.clock.now()
        o = self.c.nodes[self.observer]
        for n in sorted(self.grid.registry.state):
            if n == self.observer:
                continue
            v = o.verdicts.get(n, "ALIVE")
            st = self.grid.registry.status.get(n)
            if v in ("FAILED", "UNREACHABLE") and st in ("ACTIVE",):
                self.grid.recovery.on_fault(n, now, v, 0.9 if v == "FAILED" else 0.4)
            elif v == "ALIVE" and n in self.grid.recovery.known_down:
                self.grid.recovery.on_recovered(n, now)
        for n in self.grid.registry.nodes(("PROBATION", "QUARANTINED")):
            if n in self.grid.recovery.known_down or n not in self.grid.rejoin.st:
                continue
            healthy = o.verdicts.get(n, "ALIVE") == "ALIVE" and self.c.net.node_up.get(n, False)
            self.grid.rejoin.report(n, now, healthy, "fleet-ok", "fleet-ok")
        self.grid.scheduler.step(now, self.alive_set())
        self.grid.recovery.tick(now)


class NaiveFailover:
    def __init__(self, n_nodes: int, cpu_total: float = 4.0):
        self.cpu_total = cpu_total
        self.alive: Set[str] = {f"N{i:02d}" for i in range(n_nodes)}
        self.owner: Dict[str, str] = {}
        self.cpu: Dict[str, float] = {}
        self.crashed_order: List[str] = []

    def load(self, node: str) -> float:
        return sum(c for t, c in self.cpu.items() if self.owner.get(t) == node)

    def place_initial(self, tasks: List[Task]) -> None:
        nodes = sorted(self.alive)
        for i, t in enumerate(tasks):
            self.owner[t.task_id] = nodes[i % len(nodes)]
            self.cpu[t.task_id] = t.cpu

    def fail(self, node: str) -> None:
        self.alive.discard(node)
        self.crashed_order.append(node)
        for t in sorted(t for t, o in self.owner.items() if o == node):
            if not self.alive:
                self.owner[t] = ""
                continue
            self.owner[t] = min(sorted(self.alive), key=lambda n: self.load(n))      # blind: least loaded, no limit

    def settle(self, max_rounds: int = 50) -> None:
        for _ in range(max_rounds):
            over = [n for n in sorted(self.alive) if self.load(n) > self.cpu_total + 1e-9]
            if not over:
                return
            self.fail(over[0])

    def running_tasks(self) -> int:
        return sum(1 for o in self.owner.values() if o in self.alive)
