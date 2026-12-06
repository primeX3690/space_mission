"""Priority classes (SG-03). Policy is data: configs/resource_policy.yaml."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

ORDER = ["CRITICAL", "HIGH", "NORMAL", "DEFERRABLE"]
RANK = {p: i for i, p in enumerate(ORDER)}

DEFAULT_CLASS_POLICY = {
    "CRITICAL":   {"min_soc": 0.05, "thermal_margin_c": 0.0, "resource_fraction": 1.00, "sheddable": False},
    "HIGH":       {"min_soc": 0.20, "thermal_margin_c": 3.0, "resource_fraction": 0.95, "sheddable": True},
    "NORMAL":     {"min_soc": 0.35, "thermal_margin_c": 6.0, "resource_fraction": 0.85, "sheddable": True},
    "DEFERRABLE": {"min_soc": 0.50, "thermal_margin_c": 10.0, "resource_fraction": 0.70, "sheddable": True},
}


@dataclass
class ClassPolicy:
    min_soc: float
    thermal_margin_c: float
    resource_fraction: float
    sheddable: bool


class PriorityPolicy:
    def __init__(self, cfg: Dict[str, dict] | None = None, version: str = "default-1"):
        cfg = cfg or DEFAULT_CLASS_POLICY
        self.version = version
        self.classes = {k: ClassPolicy(**cfg[k]) for k in ORDER}
        self.hard_soc_floor = 0.02           # nothing may drive the battery below this (not even CRITICAL)

    def of(self, prio: str) -> ClassPolicy:
        return self.classes[prio]

    @staticmethod
    def rank(prio: str) -> int:
        return RANK[prio]
