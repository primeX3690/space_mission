"""Registry of nodes, their resource state and running allocations."""
from __future__ import annotations

from typing import Dict, List

from .resource_state import Allocation, ResourceState


class ResourceRegistry:
    def __init__(self):
        self.state: Dict[str, ResourceState] = {}
        self.running: Dict[str, Dict[str, Allocation]] = {}
        self.status: Dict[str, str] = {}      # ACTIVE | QUARANTINED | PROBATION | DOWN

    def add(self, rs: ResourceState) -> None:
        self.state[rs.node] = rs
        self.running.setdefault(rs.node, {})
        self.status.setdefault(rs.node, "ACTIVE")

    def allocs(self, node: str) -> List[Allocation]:
        return list(self.running.get(node, {}).values())

    def nodes(self, statuses=("ACTIVE",)) -> List[str]:
        return sorted(n for n, s in self.status.items() if s in statuses)

    def expire_finished(self, now: float) -> List[str]:
        done = []
        for d in self.running.values():
            for tid, a in list(d.items()):
                if now >= a.started + a.duration_s:
                    del d[tid]
                    done.append(tid)
        return done
