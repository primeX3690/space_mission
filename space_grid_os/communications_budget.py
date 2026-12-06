"""Bandwidth budgeting: strict priority with guaranteed shares reserved for higher classes (SG-07)."""
from __future__ import annotations

from typing import Dict, Iterable

from .resource_state import Allocation, ResourceState
from .task_priority import ORDER

RESERVED = {"CRITICAL": 0.30, "HIGH": 0.25, "NORMAL": 0.20, "DEFERRABLE": 0.0}


def headroom(rs: ResourceState, running: Iterable[Allocation], prio: str, link: str = "downlink") -> float:
    cap = rs.downlink_bps if link == "downlink" else rs.isl_bps
    used_by: Dict[str, float] = {p: 0.0 for p in ORDER}
    for a in running:
        used_by[a.priority] += a.bw_bps
    # what HIGHER classes have reserved and not yet used is off limits to lower ones
    off_limits = sum(max(RESERVED[p] * cap - used_by[p], 0.0) for p in ORDER[:ORDER.index(prio)])
    return cap - sum(used_by.values()) - off_limits
