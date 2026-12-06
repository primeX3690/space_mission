"""Deterministic state reconciliation after partition heal (ZG-10).

Rules: (1) every mutable fact is a ``Versioned`` value with an HLC ``(wall, counter, node_id)``; highest wins, ties
impossible (node id). (2) exclusive assignments (``Fenced``) order by fencing token first, so a stale owner cannot
override a newer one even with a later wall clock. (3) queued data merges as a set keyed by msg_id; expired entries
are dropped, never resurrected. (4) event logs merge as a union keyed by (node, seq). Merges are commutative,
associative and idempotent (tested)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Tuple

HLC = Tuple[float, int, str]


class HybridClock:
    def __init__(self, node: str):
        self.node = node
        self._last = (0.0, 0)

    def stamp(self, wall: float) -> HLC:
        w, c = self._last
        self._last = (wall, 0) if wall > w else (w, c + 1)
        return (self._last[0], self._last[1], self.node)

    def observe(self, remote: HLC) -> None:
        if (remote[0], remote[1]) > self._last:
            self._last = (remote[0], remote[1])


@dataclass(frozen=True)
class Versioned:
    value: Any
    hlc: HLC


@dataclass(frozen=True)
class Fenced:
    owner: str
    token: int
    hlc: HLC


def merge_lww(a: Dict[str, Versioned], b: Dict[str, Versioned]) -> Tuple[Dict[str, Versioned], List[dict]]:
    out = dict(a)
    conflicts: List[dict] = []
    for k, vb in b.items():
        va = out.get(k)
        if va is None:
            out[k] = vb
        elif va != vb:
            winner = vb if vb.hlc > va.hlc else va
            conflicts.append({"key": k, "kept": winner.value, "dropped": (va if winner is vb else vb).value})
            out[k] = winner
    return out, conflicts


def merge_fenced(a: Dict[str, Fenced], b: Dict[str, Fenced]) -> Tuple[Dict[str, Fenced], List[dict]]:
    out = dict(a)
    conflicts: List[dict] = []
    for k, fb in b.items():
        fa = out.get(k)
        if fa is None:
            out[k] = fb
        elif fa != fb:
            winner = fb if (fb.token, fb.hlc) > (fa.token, fa.hlc) else fa
            loser = fa if winner is fb else fb
            conflicts.append({"key": k, "winner": winner.owner, "winner_token": winner.token,
                              "loser": loser.owner, "loser_token": loser.token})
            out[k] = winner
    return out, conflicts


def merge_msgset(a: Dict[str, Any], b: Dict[str, Any], now: float) -> Tuple[Dict[str, Any], int, int]:
    out: Dict[str, Any] = {}
    dups = stale = 0
    for src in (a, b):
        for mid, env in src.items():
            if env.expired(now):
                stale += 1
                continue
            if mid in out:
                dups += 1
            else:
                out[mid] = env
    return out, dups, stale


def merge_events(a: Iterable[dict], b: Iterable[dict]) -> List[dict]:
    seen: Dict[Tuple[str, int], dict] = {}
    for r in list(a) + list(b):
        seen.setdefault((r["node"], r["seq"]), r)
    return sorted(seen.values(), key=lambda r: (r["t"], r["node"], r["seq"]))
