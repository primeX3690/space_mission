"""Lease-based temporary coordinator with fencing (ZG-11, ZG-12, SG-16).

Leader authority is a LEASE with a TERM, ordered by (term, lowest id wins). Leases expire by themselves. Exclusive
authority also needs QUORUM of the last committed membership, so a minority partition may have a local coordinator
but never exclusive/global authority. Local safety never depends on a leader (leaderless operation is a normal,
tested state). Fencing token = term (see space_grid_os.lease_fencing)."""
from __future__ import annotations

import functools
from dataclasses import dataclass
from typing import Optional, Set


@functools.total_ordering
class _LowestWins:
    """String wrapper with REVERSED ordering, so the lexicographically smallest id compares greatest."""
    __slots__ = ("s",)

    def __init__(self, s: str):
        self.s = s

    def __eq__(self, o):
        return self.s == o.s

    def __lt__(self, o):
        return self.s > o.s


@dataclass
class Lease:
    term: int
    leader: str
    expiry: float

    def key(self):
        # Higher term wins; within a term the LOWEST node id (plain string order) wins: a total order.
        return (self.term, _LowestWins(self.leader))


class LeaseElection:
    def __init__(self, node: str, lease_s: float = 9.0, backoff_per_rank_s: float = 1.5, startup_hold_s: float = 12.0):
        self.node = node
        self.startup_hold_s = startup_hold_s
        self._started_at: Optional[float] = None
        self.lease_s = lease_s
        self.backoff = backoff_per_rank_s
        self.current: Optional[Lease] = None
        self.highest_term = 0
        self._no_leader_since: Optional[float] = None
        self._last_renew = -1e9
        self.stepped_down_count = 0

    def leader_at(self, now: float) -> Optional[str]:
        return self.current.leader if self.current and now < self.current.expiry else None

    def term_at(self, now: float) -> int:
        return self.current.term if self.current and now < self.current.expiry else 0

    def am_leader(self, now: float) -> bool:
        return self.leader_at(now) == self.node

    def on_lease(self, lease: Lease, now: float) -> bool:
        if now >= lease.expiry:
            return False                                   # stale claim
        self.highest_term = max(self.highest_term, lease.term)
        cur = self.current if (self.current and now < self.current.expiry) else None
        if cur is None or lease.key() > cur.key() or lease.key() == cur.key():
            if cur is not None and cur.leader == self.node and lease.leader != self.node:
                self.stepped_down_count += 1
            self.current = Lease(lease.term, lease.leader,
                                 max(lease.expiry, cur.expiry if cur and cur.key() == lease.key() else 0))
            self._no_leader_since = None
            return True
        return False

    def maybe_claim(self, now: float, component: Set[str], eligible: Set[str]) -> Optional[Lease]:
        """Called every tick. Returns a Lease to flood if this node should (re)claim."""
        if self._started_at is None:
            self._started_at = now
        if self.am_leader(now) and self.node not in eligible:
            self.current = None                            # no longer eligible: relinquish; lease lapses for others
            self.stepped_down_count += 1
            return None
        if self.am_leader(now):
            if now - self._last_renew >= self.lease_s / 3.0:
                self._last_renew = now
                self.current = Lease(self.current.term, self.node, now + self.lease_s)
                return self.current
            return None
        if self.leader_at(now) is not None:
            self._no_leader_since = None
            return None
        if self._no_leader_since is None:
            self._no_leader_since = now
        if now - self._started_at < self.startup_hold_s:
            return None                                    # let topology discovery finish first
        cand = sorted(n for n in component if n in eligible)
        if self.node not in cand:
            return None
        rank = cand.index(self.node)
        if now - self._no_leader_since < rank * self.backoff:
            return None                                    # lower ranks go first
        term = self.highest_term + 1
        self.highest_term = term
        self.current = Lease(term, self.node, now + self.lease_s)
        self._last_renew = now
        return self.current


def has_quorum(component_size: int, committed_members: int) -> bool:
    return committed_members > 0 and component_size * 2 > committed_members
