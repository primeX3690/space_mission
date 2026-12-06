"""Staged re-entry of a recovered node (SG-15): QUARANTINED -> PROBATION -> STAGE_1 (25%) -> STAGE_2 (50%) -> ACTIVE.
Each stage must hold ``stage_hold_s`` with healthy checks; any failed check (or state digest mismatch) rolls back to
QUARANTINED and doubles the next hold (bounded)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

from .resource_registry import ResourceRegistry

STAGES = [("PROBATION", 0.0), ("STAGE_1", 0.25), ("STAGE_2", 0.50), ("ACTIVE", 1.0)]


@dataclass
class RejoinState:
    stage: int = 0
    entered: float = 0.0
    passes: int = 0
    hold_mult: float = 1.0
    rollbacks: int = 0


class NodeRejoin:
    def __init__(self, registry: ResourceRegistry, audit, containment=None, required_passes: int = 3, stage_hold_s: float = 120.0):
        self.reg = registry
        self.audit = audit
        self.containment = containment
        self.required = required_passes
        self.hold = stage_hold_s
        self.st: Dict[str, RejoinState] = {}
        self.load_cap: Dict[str, float] = {}

    def begin(self, node: str, now: float) -> None:
        self.st[node] = RejoinState(stage=0, entered=now)
        self.reg.status[node] = "PROBATION"
        self.load_cap[node] = 0.0
        self.audit.decision("rejoin_begin", "SG-15", node=node)

    def report(self, node: str, now: float, healthy: bool, state_digest: str, expected_digest: str) -> str:
        s = self.st.get(node)
        if s is None:
            return self.reg.status.get(node, "UNKNOWN")
        if not healthy or state_digest != expected_digest:
            return self._rollback(node, now, "unhealthy" if not healthy else "state_inconsistent")
        s.passes += 1
        if s.stage == 0:
            if s.passes >= self.required:
                self._advance(node, now)
        elif now - s.entered >= self.hold * s.hold_mult:
            self._advance(node, now)
        return self.reg.status[node]

    def _advance(self, node: str, now: float) -> None:
        s = self.st[node]
        s.stage += 1
        s.entered, s.passes = now, 0
        name, frac = STAGES[s.stage]
        self.load_cap[node] = frac
        if name == "ACTIVE":
            self.reg.status[node] = "ACTIVE"
            if self.containment:
                self.containment.release(node, now)
            self.audit.decision("rejoin_complete", "SG-15", node=node)
        else:
            self.reg.status[node] = "PROBATION"
        self.audit.decision("rejoin_stage", "SG-15", node=node, stage=name, load_cap=frac)

    def _rollback(self, node: str, now: float, why: str) -> str:
        s = self.st[node]
        s.stage, s.entered, s.passes = 0, now, 0
        s.hold_mult = min(s.hold_mult * 2.0, 8.0)
        s.rollbacks += 1
        self.load_cap[node] = 0.0
        self.reg.status[node] = "QUARANTINED"
        self.audit.decision("rejoin_rollback", "SG-15", node=node, why=why, next_hold_mult=s.hold_mult)
        return "QUARANTINED"

    def schedulable_fraction(self, node: str) -> float:
        if self.reg.status.get(node) == "ACTIVE" and node not in self.load_cap:
            return 1.0
        return self.load_cap.get(node, 1.0 if self.reg.status.get(node) == "ACTIVE" else 0.0)
