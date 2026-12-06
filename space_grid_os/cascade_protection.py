"""Cascade protection (SG-12). NORMAL -> GUARDED -> TRIPPED -> (quiet period) -> GUARDED -> NORMAL.
GUARDED rate-limits migration of non-critical tasks. TRIPPED freezes automatic migration of anything except CRITICAL.
Triggers: failures inside a sliding window, or impact analysis saying survivors cannot absorb the displaced load."""
from __future__ import annotations

from typing import List, Tuple

from mission_management.task_model import Task
from .failure_impact_analysis import ImpactReport
from .retry_circuit_breaker import RetryBudget

NORMAL, GUARDED, TRIPPED = "NORMAL", "GUARDED", "TRIPPED"


class CascadeProtection:
    def __init__(self, scheduler, audit, window_s: float = 120.0, guard_failures: int = 2, trip_failures: int = 4,
                 quiet_s: float = 180.0, migrations_per_min_guarded: float = 6.0, retry_budget: RetryBudget | None = None):
        self.sch = scheduler
        self.audit = audit
        self.window = window_s
        self.guard_n = guard_failures
        self.trip_n = trip_failures
        self.quiet = quiet_s
        self.state = NORMAL
        self.fail_times: List[float] = []
        self.last_event = -1e9
        self.migr = RetryBudget(migrations_per_min_guarded, burst=3.0)
        self.retries = retry_budget or RetryBudget(30.0, 10.0)
        scheduler.cascade = self
        self.trips = 0

    def note_failure(self, now: float, node: str, impact: ImpactReport | None = None) -> str:
        self.fail_times = [t for t in self.fail_times if now - t <= self.window] + [now]
        self.last_event = now
        prev = self.state
        n = len(self.fail_times)
        high = impact is not None and impact.cascade_risk == "HIGH"
        if n >= self.trip_n or high:
            self.state = TRIPPED
        elif n >= self.guard_n or (impact is not None and impact.cascade_risk == "ELEVATED"):
            self.state = GUARDED if self.state != TRIPPED else TRIPPED
        if self.state != prev:
            if self.state == TRIPPED:
                self.trips += 1
            self.audit.decision("cascade_state", "SG-12", frm=prev, to=self.state, failures_in_window=n, node=node,
                                risk=impact.cascade_risk if impact else None)
        return self.state

    def tick(self, now: float) -> None:
        if self.state != NORMAL and now - self.last_event > self.quiet:
            prev = self.state
            self.state = GUARDED if self.state == TRIPPED else NORMAL
            self.last_event = now
            self.audit.decision("cascade_state", "SG-12", frm=prev, to=self.state, reason="quiet_period")

    def allow_migration(self, task: Task, now: float) -> Tuple[bool, str]:
        if task.priority == "CRITICAL":
            return True, "critical_always"
        if self.state == TRIPPED:
            return False, "cascade_tripped"
        if self.state == GUARDED and not self.migr.take(now):
            return False, "guarded_rate_limit"
        return True, "ok"
