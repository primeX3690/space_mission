"""Reconcile task ownership after a partition heals (SG-16, ZG-10): higher fencing token wins; the loser must stop."""
from __future__ import annotations

from typing import Dict, List, Tuple

from mesh_ref.reconcile import Fenced, merge_fenced


def reconcile_ownership(a: Dict[str, Fenced], b: Dict[str, Fenced]) -> Tuple[Dict[str, Fenced], List[dict]]:
    merged, conflicts = merge_fenced(a, b)
    stops = [{"task": c["key"], "stop_on": c["loser"], "keep_on": c["winner"],
              "winner_token": c["winner_token"], "loser_token": c["loser_token"]} for c in conflicts]
    return merged, stops
