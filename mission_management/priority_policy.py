"""Load and validate the priority-class policy (SG-03). Policy is configuration, versioned and auditable."""
from __future__ import annotations

from typing import Any, Dict

import yaml

from space_grid_os.task_priority import ORDER, PriorityPolicy

REQUIRED = {"min_soc", "thermal_margin_c", "resource_fraction", "sheddable"}


def validate(cfg: Dict[str, Any]) -> None:
    classes = cfg.get("classes", {})
    missing = [c for c in ORDER if c not in classes]
    if missing:
        raise ValueError(f"resource_policy missing classes: {missing}")
    for c in ORDER:
        absent = REQUIRED - set(classes[c])
        if absent:
            raise ValueError(f"class {c} missing keys {sorted(absent)}")
        if not 0 <= classes[c]["min_soc"] <= 1 or not 0 < classes[c]["resource_fraction"] <= 1:
            raise ValueError(f"class {c} has out-of-range values")
    # monotonic: more important classes are never MORE restricted than less important ones
    for hi, lo in zip(ORDER, ORDER[1:]):
        a, b = classes[hi], classes[lo]
        if a["min_soc"] > b["min_soc"] or a["resource_fraction"] < b["resource_fraction"] or a["thermal_margin_c"] > b["thermal_margin_c"]:
            raise ValueError(f"policy not monotone between {hi} and {lo}")
    if classes["CRITICAL"]["sheddable"]:
        raise ValueError("CRITICAL must not be sheddable")


def load_policy(path: str) -> PriorityPolicy:
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    validate(cfg)
    return PriorityPolicy(cfg["classes"], version=str(cfg.get("version", "unversioned")))
