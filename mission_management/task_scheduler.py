"""Dependency-ordered batch submission on top of WorkloadScheduler (SG-09, SG-13)."""
from __future__ import annotations

from typing import Dict, Iterable, List

from mission_management.task_model import Task
from space_grid_os.task_priority import RANK


def _depth(by_id: Dict[str, Task], tid: str) -> int:
    deps = [d for d in by_id[tid].depends_on if d in by_id]
    return 0 if not deps else 1 + max(_depth(by_id, d) for d in deps)


def submit_batch(grid, tasks: Iterable[Task], now: float) -> List[Task]:
    """Register all tasks (rejects dependency cycles), then place dependencies-first; within the same dependency
    depth higher priority and earlier deadline first."""
    tasks = list(tasks)
    by_id = {t.task_id: t for t in tasks}
    for t in tasks:
        grid.scheduler.submit(t, now)
    ordered = sorted(tasks, key=lambda t: (_depth(by_id, t.task_id), RANK[t.priority],
                                           t.deadline if t.deadline is not None else 1e18, t.task_id))
    for t in ordered:
        grid.scheduler.place(t, now)
    return ordered
