"""Ground-truth bookkeeping for scenarios (used ONLY for scoring, never by nodes)."""
from __future__ import annotations

from typing import Dict, List, Set


class NodeRegistry:
    def __init__(self, ids: List[str]):
        self.all = list(ids)
        self.dead: Set[str] = set()
        self.fail_time: Dict[str, float] = {}

    def killed(self, n: str, t: float) -> None:
        self.dead.add(n)
        self.fail_time.setdefault(n, t)

    def revived(self, n: str) -> None:
        self.dead.discard(n)

    def alive(self) -> List[str]:
        return [n for n in self.all if n not in self.dead]
