"""Mission registers with hybrid-logical-clock versions and deterministic merge (ZG-10)."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict

from mesh_ref.reconcile import HybridClock, Versioned, merge_lww


class MissionState:
    def __init__(self, node: str):
        self.node = node
        self.clock = HybridClock(node)
        self.regs: Dict[str, Versioned] = {}
        self.conflicts: list = []

    def set(self, key: str, value: Any, wall: float) -> None:
        self.regs[key] = Versioned(value, self.clock.stamp(wall))

    def get(self, key: str, default: Any = None) -> Any:
        v = self.regs.get(key)
        return v.value if v else default

    def merge(self, other: "MissionState | Dict[str, Versioned]") -> int:
        theirs = other.regs if isinstance(other, MissionState) else other
        merged, conf = merge_lww(self.regs, theirs)
        self.regs = merged
        self.conflicts.extend(conf)
        for v in theirs.values():
            self.clock.observe(v.hlc)
        return len(conf)

    def digest(self) -> str:
        body = json.dumps({k: [v.value, list(v.hlc)] for k, v in sorted(self.regs.items())}, sort_keys=True, default=str)
        return hashlib.sha256(body.encode()).hexdigest()
