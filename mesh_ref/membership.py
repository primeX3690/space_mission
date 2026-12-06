"""Evidence-based failure vs unreachability classification (SG-10, ZG-08).

  ALIVE        X's LSA is fresh and X is reachable in the observer's graph.
  SUSPECT      X silent, evidence incomplete (inside the grace window).
  FAILED       X's own LSA expired AND every last-known neighbour of X is reachable by the observer and no longer
               lists X (>= k independent confirmers). Anything less is conservative: a silent cluster could be dead
               OR cut off and no local evidence can tell those apart. Safety therefore never depends on this
               label; task ownership uses leases (space_grid_os).
  UNREACHABLE  X silent but some last-known neighbours are unreachable too: consistent with a partition.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Set

ALIVE, SUSPECT, FAILED, UNREACHABLE = "ALIVE", "SUSPECT", "FAILED", "UNREACHABLE"


@dataclass
class Verdict:
    node: str
    state: str
    confidence: float
    confirmers: int
    last_neighbors: int


class FailureDetector:
    def __init__(self, min_confirmers: int = 2, suspect_grace_s: float = 6.0):
        self.min_confirmers = min_confirmers
        self.suspect_grace_s = suspect_grace_s
        self.history: Dict[str, Dict] = {}
        self._first_silent: Dict[str, float] = {}

    def observe_lsdb(self, lsdb: Dict[str, dict]) -> None:
        for o, r in lsdb.items():
            self.history[o] = {"t": r["t_origin"], "nbrs": set(r["links"])}

    def classify(self, target: str, now: float, lsdb: Dict[str, dict], reachable: Set[str], lsa_max_age: float) -> Verdict:
        h = self.history.get(target)
        rec = lsdb.get(target)
        own_fresh = rec is not None and now - rec["t_origin"] <= lsa_max_age
        if own_fresh and target in reachable:
            self._first_silent.pop(target, None)
            return Verdict(target, ALIVE, 1.0, 0, len(rec["links"]))
        nbrs: Set[str] = set(h["nbrs"]) if h else set()
        self._first_silent.setdefault(target, now)
        silent_for = now - self._first_silent[target]
        if not nbrs:
            return Verdict(target, SUSPECT if silent_for < self.suspect_grace_s else UNREACHABLE, 0.0, 0, 0)
        reach_nbrs = [n for n in nbrs if n in reachable and n != target]
        confirmers = 0
        for n in reach_nbrs:
            r = lsdb.get(n)
            if r is not None and now - r["t_origin"] <= lsa_max_age and target not in r["links"]:
                confirmers += 1
        conf = confirmers / len(nbrs)
        need = min(self.min_confirmers, len(nbrs))
        unaccounted = [n for n in nbrs if n != target and n not in reachable]
        if confirmers >= need and not unaccounted:
            return Verdict(target, FAILED, conf, confirmers, len(nbrs))
        if not reach_nbrs:
            return Verdict(target, UNREACHABLE, conf, confirmers, len(nbrs))
        if silent_for < self.suspect_grace_s:
            return Verdict(target, SUSPECT, conf, confirmers, len(nbrs))
        return Verdict(target, UNREACHABLE, conf, confirmers, len(nbrs))
