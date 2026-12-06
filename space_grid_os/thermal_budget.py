"""First-order lumped thermal model for admission (SG-05): T(t) = T_ss + (T0 - T_ss) exp(-t/tau),
T_ss = T_amb + R * P_diss. The response is monotonic so the PEAK over an interval is max(T0, T_end).
Limits are configuration that must come from validated thermal analysis; defaults are simulation placeholders."""
from __future__ import annotations

import math
from typing import Iterable

from .resource_state import Allocation, ResourceState


def steady_state(rs: ResourceState, dissipation_w: float) -> float:
    return rs.ambient_c + rs.thermal_r_k_per_w * dissipation_w


def temp_after(rs: ResourceState, running: Iterable[Allocation], extra_heat_w: float, t0: float, duration_s: float) -> float:
    heat = rs.base_load_w * 0.8 + sum(a.heat_w for a in running if a.started + a.duration_s > t0) + extra_heat_w
    t_ss = steady_state(rs, heat)
    return t_ss + (rs.temp_c - t_ss) * math.exp(-duration_s / rs.thermal_tau_s)


def peak_temp(rs: ResourceState, running: Iterable[Allocation], extra_heat_w: float, t0: float, duration_s: float) -> float:
    return max(rs.temp_c, temp_after(rs, running, extra_heat_w, t0, duration_s))


def time_to_cool(rs: ResourceState, heat_w: float, target_c: float) -> float:
    """Seconds until the node cools to target_c under heat_w dissipation (inf if never)."""
    t_ss = steady_state(rs, heat_w)
    if rs.temp_c <= target_c:
        return 0.0
    if t_ss >= target_c:
        return float("inf")
    return -rs.thermal_tau_s * math.log((target_c - t_ss) / (rs.temp_c - t_ss))


def headroom_c(rs: ResourceState) -> float:
    return rs.temp_limit_c - rs.temp_c
