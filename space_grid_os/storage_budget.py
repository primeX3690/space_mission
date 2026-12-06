"""Storage admission (SG-06)."""
from __future__ import annotations

from typing import Iterable

from .resource_state import Allocation, ResourceState


def available(rs: ResourceState, running: Iterable[Allocation], fraction: float) -> float:
    return rs.storage_total_mb * fraction - rs.storage_used_mb - sum(a.storage_mb for a in running)
