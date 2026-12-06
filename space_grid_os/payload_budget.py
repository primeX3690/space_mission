"""Payload capability and permission checks (SG-08)."""
from __future__ import annotations

from typing import Iterable, Optional, Tuple

from .resource_state import ResourceState


def check(rs: ResourceState, required_caps: Iterable[str], required_perms: Iterable[str],
          geometry_ok: Optional[bool] = None) -> Tuple[bool, str]:
    miss = set(required_caps) - rs.payload_caps
    if miss:
        return False, f"missing_capability:{','.join(sorted(miss))}"
    pm = set(required_perms) - rs.permissions
    if pm:
        return False, f"missing_permission:{','.join(sorted(pm))}"
    if geometry_ok is False:
        return False, "geometry_not_viable"
    return True, "ok"
