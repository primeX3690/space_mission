"""Fault containment (SG-11): isolate bad nodes/services and cap message storms."""
from __future__ import annotations

from typing import Dict, Set

from .resource_registry import ResourceRegistry


class TokenBucket:
    def __init__(self, rate_per_s: float, burst: float):
        self.rate, self.burst, self.tokens, self.t = rate_per_s, burst, burst, 0.0

    def allow(self, now: float, n: float = 1.0) -> bool:
        self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= n:
            self.tokens -= n
            return True
        return False


class Containment:
    def __init__(self, registry: ResourceRegistry, audit, msg_rate_per_s: float = 20.0, burst: float = 40.0,
                 storm_strikes: int = 25):
        self.reg = registry
        self.audit = audit
        self.rate, self.burst = msg_rate_per_s, burst
        self.storm_strikes = storm_strikes
        self._buckets: Dict[str, TokenBucket] = {}
        self._strikes: Dict[str, int] = {}
        self.isolated: Set[str] = set()
        self.dropped_msgs = 0

    def isolate(self, node: str, reason: str, now: float) -> None:
        if node in self.isolated:
            return
        self.isolated.add(node)
        if self.reg.status.get(node) != "DOWN":
            self.reg.status[node] = "QUARANTINED"
        self.audit.decision("isolate", "SG-11", node=node, reason=reason, t=now)

    def release(self, node: str, now: float) -> None:
        self.isolated.discard(node)
        self._strikes.pop(node, None)
        self.audit.decision("isolate_release", "SG-15", node=node, t=now)

    def allow_message(self, src: str, now: float) -> bool:
        if src in self.isolated:
            self.dropped_msgs += 1
            return False
        b = self._buckets.setdefault(src, TokenBucket(self.rate, self.burst))
        if b.allow(now):
            return True
        self.dropped_msgs += 1
        self._strikes[src] = self._strikes.get(src, 0) + 1
        if self._strikes[src] >= self.storm_strikes:
            self.isolate(src, "message_storm", now)
        return False
