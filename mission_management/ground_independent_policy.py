"""Build the authenticated autonomy policy bundle from configuration (ZG-01, ZG-13)."""
from __future__ import annotations

from typing import Any, Dict

import yaml

from mesh_ref.autonomy import AutonomyPolicy

TASK_ACTION = {"payload": "run_payload_task", "routing": "reroute_traffic", "shed": "shed_deferrable"}   # unmapped = not allowed


def load_policy(path: str, key: bytes) -> AutonomyPolicy:
    with open(path, encoding="utf-8") as f:
        c: Dict[str, Any] = yaml.safe_load(f)["autonomy"]
    return AutonomyPolicy(c["policy_id"], float(c["valid_from"]), float(c["valid_until"]), set(c["allowed_actions"]),
                          float(c["max_autonomous_s"]), dict(c.get("action_budget", {}))).seal(key)
