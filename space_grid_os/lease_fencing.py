"""Leases with fencing tokens for exclusive ownership (SG-16, ZG-11). Tokens strictly increase per resource; the
resource gate rejects any token lower than the highest it honoured, so a stale owner returning after a partition
cannot act even if its own clock thinks its lease is valid. Leases expire by themselves."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass
class LeaseRec:
    owner: str
    token: int
    expiry: float


class LeaseTable:
    def __init__(self):
        self._cur: Dict[str, LeaseRec] = {}
        self._max_token: Dict[str, int] = {}

    def holder(self, resource: str, now: float) -> Optional[LeaseRec]:
        l = self._cur.get(resource)
        return l if l and now < l.expiry else None

    def acquire(self, resource: str, owner: str, now: float, ttl: float) -> Optional[LeaseRec]:
        cur = self.holder(resource, now)
        if cur is not None and cur.owner != owner:
            return None
        if cur is not None:
            cur.expiry = now + ttl
            return cur
        tok = self._max_token.get(resource, 0) + 1
        self._max_token[resource] = tok
        rec = LeaseRec(owner, tok, now + ttl)
        self._cur[resource] = rec
        return rec

    def renew(self, resource: str, owner: str, token: int, now: float, ttl: float) -> bool:
        cur = self.holder(resource, now)
        if cur is None or cur.owner != owner or cur.token != token:
            return False
        cur.expiry = now + ttl
        return True

    def release(self, resource: str, owner: str, token: int) -> bool:
        cur = self._cur.get(resource)
        if cur and cur.owner == owner and cur.token == token:
            del self._cur[resource]
            return True
        return False

    def validate(self, resource: str, token: int) -> Tuple[bool, str]:
        hi = self._max_token.get(resource, 0)
        if token < hi:
            return False, f"stale_token:{token}<{hi}"
        self._max_token[resource] = token
        return True, "ok"
