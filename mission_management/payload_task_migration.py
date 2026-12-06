"""Rules for moving a payload task between satellites (SG-08, SG-13). Allowed only if: task migratable; receiver has the
capability AND permission; geometry viable (caller-supplied); receiver passes full admission control; and the task state
can be handed over within the available contact window at the available link rate."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from mission_management.task_model import Task
from space_grid_os.admission_control import ADMIT


@dataclass
class MigrationVerdict:
    allowed: bool
    reasons: List[str] = field(default_factory=list)
    handover_s: Optional[float] = None


def check_migration(grid, task: Task, dst: str, now: float, geometry_ok: Optional[bool] = None, state_bytes: int = 0,
                    link_bps: float = 0.0, contact_window_s: float = 0.0) -> MigrationVerdict:
    why: List[str] = []
    if not task.migratable or task.pinned_node:
        why.append("task_not_migratable")
    d = grid.admission.evaluate(task, dst, now, geometry_ok=geometry_ok, ignore_allocs={task.task_id})
    if d.verdict != ADMIT:
        why.extend(f"dst:{r}" for r in d.reasons)
    handover = None
    if state_bytes > 0:
        if link_bps <= 0:
            why.append("no_link_for_state_handover")
        else:
            handover = state_bytes * 8.0 / link_bps
            if handover > contact_window_s:
                why.append(f"handover_exceeds_contact_window:{handover:.1f}s>{contact_window_s:.1f}s")
    return MigrationVerdict(not why, why, handover)
