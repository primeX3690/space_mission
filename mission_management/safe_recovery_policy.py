"""Exit criteria for SAFE mode (SG-15, ZG-14): leave only when everything checked is healthy and stable."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SafeExitCriteria:
    min_soc: float = 0.45
    max_temp_margin_c: float = 8.0
    min_stable_s: float = 300.0
    require_ground_or_policy: bool = True


def may_exit_safe(soc: float, temp_c: float, temp_limit_c: float, stable_for_s: float, ground_present: bool,
                  policy_valid: bool, c: SafeExitCriteria = SafeExitCriteria()) -> tuple:
    reasons = []
    if soc < c.min_soc:
        reasons.append("battery_low")
    if temp_limit_c - temp_c < c.max_temp_margin_c:
        reasons.append("thermal_margin")
    if stable_for_s < c.min_stable_s:
        reasons.append("not_stable_long_enough")
    if c.require_ground_or_policy and not (ground_present or policy_valid):
        reasons.append("no_authority")
    return (not reasons), reasons
