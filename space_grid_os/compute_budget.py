"""Compute / memory admission (SG-06)."""
from __future__ import annotations

from typing import Iterable, Tuple

from .resource_state import Allocation, ResourceState


def available(rs: ResourceState, running: Iterable[Allocation], fraction: float) -> Tuple[float, float]:
    running = list(running)
    return rs.cpu_total * fraction - sum(a.cpu for a in running), rs.mem_total_mb * fraction - sum(a.mem_mb for a in running)
