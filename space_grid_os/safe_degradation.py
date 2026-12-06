"""Safe degradation (SG-14): shed by policy, keep the minimum safe service set.
0 NORMAL; 1 SHED_DEFERRABLE; 2 SHED_NORMAL (+NORMAL); 3 MIN_SAFE (only CRITICAL). Hysteresis avoids flapping."""
from __future__ import annotations

from typing import List, Optional, Set

from mission_management.task_model import RUNNING, Task
from .admission_control import ADMIT, Decision
from .resource_registry import ResourceRegistry
from .task_priority import RANK

LEVELS = ["NORMAL", "SHED_DEFERRABLE", "SHED_NORMAL", "MIN_SAFE"]
SHED_CLASSES = {0: [], 1: ["DEFERRABLE"], 2: ["DEFERRABLE", "NORMAL"], 3: ["DEFERRABLE", "NORMAL", "HIGH"]}


class DegradationManager:
    def __init__(self, scheduler, registry: ResourceRegistry, audit, enter=(0.80, 0.92, 0.98), leave=(0.65, 0.78, 0.90)):
        self.sch = scheduler
        self.reg = registry
        self.audit = audit
        self.enter, self.leave = enter, leave
        self.level = 0
        scheduler.degradation = self

    def utilisation(self) -> float:
        cap = used = 0.0
        for n in self.reg.nodes(("ACTIVE",)):
            cap += self.reg.state[n].cpu_total
            used += sum(a.cpu for a in self.reg.allocs(n))
        return used / cap if cap > 0 else 1.0

    def evaluate(self, now: float) -> int:
        u = self.utilisation()
        lvl = self.level
        while lvl < 3 and u >= self.enter[lvl]:
            lvl += 1
        while lvl > 0 and u < self.leave[lvl - 1]:
            lvl -= 1
        if lvl != self.level:
            self.audit.decision("degradation_level", "SG-14", frm=LEVELS[self.level], to=LEVELS[lvl], utilisation=round(u, 3))
            self.level = lvl
        if self.level > 0:
            for t in sorted(self.sch.tasks.values(), key=lambda x: (-RANK[x.priority], x.task_id)):
                if t.state == RUNNING and t.priority in SHED_CLASSES[self.level]:
                    self.sch.shed(t, now, f"degradation:{LEVELS[self.level]}")
        return self.level

    def admits_priority(self, prio: str) -> bool:
        return prio not in SHED_CLASSES[self.level]

    def make_room(self, task: Task, now: float, exclude: Set[str]) -> Optional[Decision]:
        """Shed lower-priority tasks on ONE node until ``task`` is admissible. Cheapest node wins."""
        best = None
        for n in self.reg.nodes(("ACTIVE",)):
            if n in exclude or (task.pinned_node and n != task.pinned_node):
                continue
            victims: List[Task] = sorted(
                [t for t in self.sch.running_on(n)
                 if RANK[t.priority] > RANK[task.priority] and self.sch.policy.of(t.priority).sheddable],
                key=lambda t: (-RANK[t.priority], -t.cpu, t.task_id))
            chosen: List[Task] = []
            ign: Set[str] = set()
            ok = self.sch.adm.evaluate(task, n, now, ignore_allocs=ign, record=False).verdict == ADMIT
            for v in victims:
                if ok:
                    break
                chosen.append(v)
                ign.add(v.task_id)
                ok = self.sch.adm.evaluate(task, n, now, ignore_allocs=ign, record=False).verdict == ADMIT
            if ok:
                cost = (len(chosen), -max([RANK[v.priority] for v in chosen], default=0))
                if best is None or cost < best[0]:
                    best = (cost, n, chosen)
        if best is None:
            return None
        _, n, chosen = best
        for v in chosen:
            self.sch.shed(v, now, f"make_room_for:{task.task_id}")
        return self.sch._start(task, n, now)
