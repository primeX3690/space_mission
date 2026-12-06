"""Per-node resource state with timestamp and confidence (SG-01). Units: W, Wh, degC, MB, bit/s, s."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Set, Tuple


@dataclass
class ResourceState:
    node: str
    t: float = 0.0
    battery_wh: float = 100.0
    battery_capacity_wh: float = 100.0
    solar_w: float = 60.0
    base_load_w: float = 20.0
    eclipses: List[Tuple[float, float]] = field(default_factory=list)
    cpu_total: float = 4.0
    mem_total_mb: float = 2048.0
    storage_total_mb: float = 8192.0
    storage_used_mb: float = 0.0
    downlink_bps: float = 2_000_000.0
    isl_bps: float = 5_000_000.0
    temp_c: float = 20.0
    temp_limit_c: float = 60.0
    ambient_c: float = 10.0
    thermal_r_k_per_w: float = 0.35
    thermal_tau_s: float = 900.0
    payload_caps: Set[str] = field(default_factory=set)
    permissions: Set[str] = field(default_factory=set)
    healthy: bool = True
    confidence_tau_s: float = 120.0

    def confidence(self, now: float) -> float:
        return math.exp(-max(now - self.t, 0.0) / self.confidence_tau_s)

    def in_eclipse(self, t: float) -> bool:
        return any(s <= t < e for s, e in self.eclipses)

    def soc(self) -> float:
        return self.battery_wh / self.battery_capacity_wh


@dataclass
class Allocation:
    task_id: str
    power_w: float = 0.0
    heat_w: float = 0.0
    cpu: float = 0.0
    mem_mb: float = 0.0
    storage_mb: float = 0.0
    bw_bps: float = 0.0
    priority: str = "NORMAL"
    started: float = 0.0
    duration_s: float = 0.0
