"""Node-local policy ("swarm intelligence") that uses ONLY local state (ZG-01, ZG-09, ZG-13). Decisions are
LOCAL-level (never need a vote) and are authorised through the node's AutonomyController."""
from __future__ import annotations

from typing import List


class SwarmAI:
    def __init__(self, node, min_degree: int = 2):
        self.node = node
        self.min_degree = min_degree
        self.actions: List[tuple] = []

    def decide(self, now: float) -> List[str]:
        n = self.node
        want = []
        if len(n.neighbors) < self.min_degree:
            want.append("emit_beacon")
        if len(n.store) > 0.8 * n.store.max_packets:
            want.append("shed_deferrable")
        if n.in_minority:
            want.append("store_critical_data")
        if len(n.neighbors) == 0:
            want.append("maintain_power_positive")
        out: List[str] = []
        for act in want:
            ok, why = n.autonomy.authorize(act, now)
            self.actions.append((now, act, ok, why))
            if ok:
                out.append(act)
        return out
