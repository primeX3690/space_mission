"""Eclipse-aware battery projection (SG-04). Forward-simulates SOC with the eclipse FORECAST, solar generation,
baseline load, running allocations and the candidate task. A budget model for admission decisions, not a validated
EPS model (that is physics_orbital_engine)."""
from __future__ import annotations

from typing import Iterable, List, Tuple

from .resource_state import Allocation, ResourceState

CHARGE_EFF = 0.95
DISCHARGE_EFF = 0.95
HORIZON_S = 6 * 3600.0       # ~4 LEO orbits; longer tasks are judged on this window
MAX_STEPS = 720


def project_soc(rs: ResourceState, running: Iterable[Allocation], extra_w: float, t0: float, duration_s: float,
                step_s: float = 30.0) -> Tuple[float, List[Tuple[float, float]]]:
    """(minimum SOC over [t0, t0+min(duration, HORIZON)], trace). Step grows for long windows (<= MAX_STEPS iterations)."""
    duration_s = min(duration_s, HORIZON_S)
    step_s = max(step_s, duration_s / MAX_STEPS)
    wh, cap = rs.battery_wh, rs.battery_capacity_wh
    run_w = sum(a.power_w for a in running if a.started + a.duration_s > t0)
    t, end = t0, t0 + duration_s
    min_soc = wh / cap
    trace = [(t, min_soc)]
    while t < end - 1e-9:
        dt = min(step_s, end - t)
        gen = 0.0 if rs.in_eclipse(t + dt / 2) else rs.solar_w
        net = gen - (rs.base_load_w + run_w + extra_w)
        wh += (net * CHARGE_EFF if net > 0 else net / DISCHARGE_EFF) * dt / 3600.0
        wh = max(0.0, min(cap, wh))
        t += dt
        soc = wh / cap
        min_soc = min(min_soc, soc)
        trace.append((t, soc))
    return min_soc, trace


def next_sunlit_time(rs: ResourceState, t: float) -> float:
    for s, e in sorted(rs.eclipses):
        if s <= t < e:
            return e
    return t
