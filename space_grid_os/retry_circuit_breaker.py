"""Circuit breakers, bounded retry and a global retry budget (SG-11, SG-12).
CLOSED -> OPEN after ``failure_threshold`` consecutive failures; OPEN refuses until ``cooldown_s``; HALF_OPEN allows
``half_open_probes`` trials (success closes, failure re-opens with doubled cooldown, bounded). RetryBudget is a token
bucket shared system-wide so many breakers cannot together create a retry storm."""
from __future__ import annotations

from typing import Dict

CLOSED, OPEN, HALF_OPEN = "CLOSED", "OPEN", "HALF_OPEN"


class CircuitBreaker:
    def __init__(self, name: str, failure_threshold: int = 3, cooldown_s: float = 30.0, max_cooldown_s: float = 600.0,
                 half_open_probes: int = 1, log=None):
        self.name = name
        self.threshold = failure_threshold
        self.base_cooldown = cooldown_s
        self.cooldown = cooldown_s
        self.max_cooldown = max_cooldown_s
        self.probes = half_open_probes
        self.state = CLOSED
        self.fails = 0
        self.opened_at = 0.0
        self._probe_used = 0
        self.log = log
        self.trips = 0

    def allow(self, now: float) -> bool:
        if self.state == OPEN and now - self.opened_at >= self.cooldown:
            self.state = HALF_OPEN
            self._probe_used = 0
        if self.state == CLOSED:
            return True
        if self.state == HALF_OPEN and self._probe_used < self.probes:
            self._probe_used += 1
            return True
        return False

    def success(self, now: float) -> None:
        if self.state == HALF_OPEN:
            self.cooldown = self.base_cooldown
            if self.log:
                self.log.emit("breaker.closed", "SG-12", breaker=self.name)
        self.state = CLOSED
        self.fails = 0

    def failure(self, now: float) -> None:
        if self.state == HALF_OPEN:
            self.cooldown = min(self.cooldown * 2, self.max_cooldown)
            self._open(now)
            return
        self.fails += 1
        if self.fails >= self.threshold:
            self._open(now)

    def _open(self, now: float) -> None:
        self.state = OPEN
        self.opened_at = now
        self.trips += 1
        self.fails = 0
        if self.log:
            self.log.emit("breaker.open", "SG-12", breaker=self.name, cooldown=self.cooldown)


class RetryBudget:
    def __init__(self, per_minute: float = 20.0, burst: float = 10.0):
        self.rate = per_minute / 60.0
        self.burst = burst
        self.tokens = burst
        self.t = 0.0
        self.denied = 0

    def take(self, now: float, n: float = 1.0) -> bool:
        self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= n:
            self.tokens -= n
            return True
        self.denied += 1
        return False


def backoff_s(attempt: int, base: float = 5.0, cap: float = 300.0) -> float:
    return min(cap, base * (2 ** max(attempt - 1, 0)))


class BreakerRegistry:
    def __init__(self, log=None, **kw):
        self.log = log
        self.kw = kw
        self._b: Dict[str, CircuitBreaker] = {}

    def get(self, name: str) -> CircuitBreaker:
        if name not in self._b:
            self._b[name] = CircuitBreaker(name, log=self.log, **self.kw)
        return self._b[name]

    def open_count(self) -> int:
        return sum(1 for b in self._b.values() if b.state == OPEN)
