"""Recovery manager: turns mesh/health evidence into scheduler actions."""
from __future__ import annotations

from typing import Dict, List, Set

from .failure_impact_analysis import analyze


class RecoveryManager:
    def __init__(self, registry, scheduler, cascade, degradation, containment, rejoin, audit):
        self.reg, self.sch, self.cascade, self.deg = registry, scheduler, cascade, degradation
        self.cont, self.rejoin, self.audit = containment, rejoin, audit
        self.known_down: Set[str] = set()
        self.detected_at: Dict[str, float] = {}

    def on_fault(self, node: str, now: float, kind: str, confidence: float) -> None:
        """kind: FAILED | UNREACHABLE. Marks the node, analyses impact, never reassigns before lease expiry."""
        if node in self.known_down:
            return
        self.known_down.add(node)
        self.detected_at[node] = now
        self.reg.status[node] = "DOWN"
        impact = analyze(sorted(self.known_down), self.reg, self.sch)
        self.audit.decision("fault", "SG-10", node=node, fault_kind=kind, confidence=round(confidence, 3),
                            affected=len(impact.affected_tasks), dependants=len(impact.dependants),
                            critical=len(impact.critical_affected), risk=impact.cascade_risk, absorbable=impact.absorbable)
        self.cascade.note_failure(now, node, impact)
        if self.deg is not None:
            self.deg.evaluate(now)

    def tick(self, now: float) -> List[str]:
        """Reassign tasks of down nodes whose leases have expired; bounded by the cascade guard."""
        moved: List[str] = []
        for n in sorted(self.known_down):
            for t in self.sch.reassign_from(n, now, only_expired=True):
                moved.append(t.task_id)
        self.cascade.tick(now)
        if self.deg is not None:
            self.deg.evaluate(now)
        return moved

    def on_recovered(self, node: str, now: float) -> None:
        if node in self.known_down:
            self.known_down.discard(node)
            self.rejoin.begin(node, now)
