"""Re-plan around lost nodes (SG-13). Pure function; the scheduler still enforces admission."""
from __future__ import annotations

from typing import Dict, Iterable

from mission_management.distributed_task_allocation import allocate
from mission_management.task_model import Task


def replan(tasks: Iterable[Task], capacity: Dict[str, float], used: Dict[str, float], lost: Iterable[str]) -> Dict[str, str]:
    lost = set(lost)
    cap = {n: c for n, c in capacity.items() if n not in lost}
    return allocate(tasks, cap, {n: u for n, u in used.items() if n in cap})
