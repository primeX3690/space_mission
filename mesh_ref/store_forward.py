"""Store-carry-forward buffer (ZG-06, ZG-15).

Hard byte/packet limits; priority classes CRITICAL > HIGH > NORMAL > DEFERRABLE; when full evict the lowest
priority then oldest, never a strictly higher class to admit a lower one; per-class reserves; expiry; every outcome
counted. No guaranteed delivery is claimed."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .messages import Envelope, PRIORITIES


@dataclass
class StoreStats:
    enqueued: int = 0
    forwarded: int = 0
    expired: int = 0
    evicted: int = 0
    rejected_full: int = 0
    bytes_in_use_peak: int = 0


class StoreCarryForward:
    def __init__(self, max_bytes: int = 256_000, max_packets: int = 512,
                 per_class_reserve: Optional[Dict[str, float]] = None):
        self.max_bytes = max_bytes
        self.max_packets = max_packets
        self.reserve = per_class_reserve or {"CRITICAL": 0.25, "HIGH": 0.15}
        self._q: List[Envelope] = []
        self.stats = StoreStats()

    def bytes_used(self) -> int:
        return sum(e.size_bytes() for e in self._q)

    def __len__(self) -> int:
        return len(self._q)

    def _rank(self, e: Envelope) -> int:
        return PRIORITIES.get(e.priority, 2)

    def purge_expired(self, now: float) -> List[Envelope]:
        keep, gone = [], []
        for e in self._q:
            (gone if e.expired(now) else keep).append(e)
        self._q = keep
        self.stats.expired += len(gone)
        return gone

    def enqueue(self, env: Envelope, now: float) -> bool:
        self.purge_expired(now)
        if env.expired(now):
            self.stats.expired += 1
            return False
        if any(e.msg_id == env.msg_id for e in self._q):
            return True
        size = env.size_bytes()
        rank = self._rank(env)
        reserved = sum(frac for cls, frac in self.reserve.items() if PRIORITIES[cls] < rank)
        usable = int(self.max_bytes * (1.0 - reserved))
        while self.bytes_used() + size > usable or len(self._q) >= self.max_packets:
            victim = self._pick_victim(rank)
            if victim is None:
                self.stats.rejected_full += 1
                return False
            self._q.remove(victim)
            self.stats.evicted += 1
        self._q.append(env)
        self.stats.enqueued += 1
        self.stats.bytes_in_use_peak = max(self.stats.bytes_in_use_peak, self.bytes_used())
        return True

    def _pick_victim(self, incoming_rank: int) -> Optional[Envelope]:
        cands = [e for e in self._q if self._rank(e) >= incoming_rank]
        if not cands:
            return None
        cands.sort(key=lambda e: (-self._rank(e), e.t_sent))
        return cands[0]

    def drain(self, now: float, can_send) -> List[Envelope]:
        """Release packets, highest priority first, for which ``can_send(env)`` returns True."""
        self.purge_expired(now)
        sent: List[Envelope] = []
        for e in sorted(self._q, key=lambda x: (self._rank(x), x.t_sent)):
            if can_send(e):
                self._q.remove(e)
                self.stats.forwarded += 1
                sent.append(e)
        return sent
