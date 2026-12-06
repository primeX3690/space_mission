"""Load + validate scenario YAML."""
from __future__ import annotations

import os
from typing import Any, Dict, List

from .config import ROOT, load_yaml

KNOWN_ACTIONS = {"kill_nodes", "revive_nodes", "cut_link", "restore_link", "partition", "heal", "ground", "ground_cmd",
                 "replay", "forge_beacon", "send", "forge_data", "revoke_key", "set_resource", "add_tasks", "fail_grid_nodes",
                 "recover_grid_nodes", "grid_health_report"}
OPS = {">=", "<=", "==", ">", "<", "!="}


def load_scenario(name_or_path: str) -> Dict[str, Any]:
    p = name_or_path
    if not os.path.exists(p):
        p = os.path.join(ROOT, "scenarios", name_or_path if name_or_path.endswith(".yaml") else name_or_path + ".yaml")
    spec = load_yaml(p)
    errs = validate(spec)
    if errs:
        raise ValueError(f"{p}: " + "; ".join(errs))
    spec["_path"] = p
    return spec


def validate(spec: Dict[str, Any]) -> List[str]:
    errs = []
    for k in ("name", "requirements", "constellation", "duration_s", "checks"):
        if k not in spec:
            errs.append(f"missing '{k}'")
    for ev in spec.get("events", []):
        if "t" not in ev or "action" not in ev:
            errs.append(f"event needs t+action: {ev}")
        elif ev["action"] not in KNOWN_ACTIONS:
            errs.append(f"unknown action {ev['action']}")
    for ch in spec.get("checks", []):
        if not {"id", "req", "metric", "op", "value"} <= set(ch):
            errs.append(f"check incomplete: {ch}")
        elif ch["op"] not in OPS:
            errs.append(f"bad op {ch['op']}")
    ts = [e["t"] for e in spec.get("events", []) if "t" in e]
    if ts != sorted(ts):
        errs.append("events must be sorted by t")
    return errs
