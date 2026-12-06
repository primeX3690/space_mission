"""Apply physics-derived contact windows to the mesh simulator's physical links."""
from __future__ import annotations

from typing import Dict, List, Tuple

from mesh_ref.netsim import lk


def apply_contact_plan(constellation, orbital, time_offset: float = 0.0) -> Dict[Tuple[str, str], List[Tuple[float, float]]]:
    plan = {}
    for a, b in constellation.edges:
        w = [(s + time_offset, e + time_offset) for s, e in orbital.contact_windows(a, b)]
        constellation.net.links[lk(a, b)].windows = w
        plan[(a, b)] = w
    return plan
