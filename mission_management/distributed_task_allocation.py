"""Leaderless deterministic allocation (ZG-09, ZG-12). Every node runs the SAME pure function over the SAME snapshot
(sorted inputs, explicit tie-breaks), so nodes with identical views reach identical plans without votes. Nodes with
different views may disagree; fencing tokens (lease_fencing) then make the disagreement harmless."""
from __future__ import annotations

from typing import Dict, Iterable

from mission_management.task_model import Task
from space_grid_os.task_priority import RANK


def allocate(tasks: Iterable[Task], capacity: Dict[str, float], used: Dict[str, float]) -> Dict[str, str]:
    """Greedy: highest priority first, then earliest deadline, then id; node with most free cpu wins (ties by id)."""
    free = {n: capacity[n] - used.get(n, 0.0) for n in sorted(capacity)}
    plan: Dict[str, str] = {}
    for t in sorted(tasks, key=lambda t: (RANK[t.priority], t.deadline if t.deadline is not None else 1e18, t.task_id)):
        cands = [t.pinned_node] if t.pinned_node else sorted(free, key=lambda n: (-free[n], n))
        for n in cands:
            if n in free and free[n] >= t.cpu:
                plan[t.task_id] = n
                free[n] -= t.cpu
                break
    return plan
