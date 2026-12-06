"""Mission task model (shared/schemas/mission_task.schema.json)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Set

PENDING, RUNNING, DEFERRED, REJECTED, SHED, DONE, MIGRATING = (
    "PENDING", "RUNNING", "DEFERRED", "REJECTED", "SHED", "DONE", "MIGRATING")


@dataclass
class Task:
    task_id: str
    priority: str = "NORMAL"
    duration_s: float = 300.0
    power_w: float = 5.0
    heat_w: float = 4.0
    cpu: float = 0.5
    mem_mb: float = 128.0
    storage_mb: float = 64.0
    bw_bps: float = 0.0
    link: str = "downlink"
    payload_caps: Set[str] = field(default_factory=set)
    permissions: Set[str] = field(default_factory=set)
    depends_on: List[str] = field(default_factory=list)
    deadline: Optional[float] = None
    pinned_node: Optional[str] = None
    migratable: bool = True
    state: str = PENDING
    owner: Optional[str] = None
    token: int = 0
    attempts: int = 0
    history: List[str] = field(default_factory=list)

    def note(self, t: float, what: str) -> None:
        self.history.append(f"{t:.1f}:{what}")
