"""Discrete-event network simulator: the physical layer under the mesh.

The simulator owns *physical truth* (which links/nodes really work). Nodes learn about it only through
HELLO/LSA messages, never by reading this object."""
from __future__ import annotations

import copy
import heapq
import random
from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Optional, Tuple

from .messages import Envelope


def lk(a: str, b: str) -> FrozenSet[str]:
    return frozenset((a, b))


@dataclass
class PhysLink:
    a: str
    b: str
    latency_s: float = 0.02
    capacity_Bps: float = 200_000.0
    loss: float = 0.0
    up: bool = True
    windows: Optional[List[Tuple[float, float]]] = None      # contact plan; None = always

    def active(self, t: float) -> bool:
        if not self.up:
            return False
        if self.windows is None:
            return True
        return any(s <= t < e for s, e in self.windows)


class SimNetwork:
    def __init__(self, clock, seed: int = 1, log=None):
        self.clock = clock
        self.rng = random.Random(seed)
        self.log = log
        self.nodes: Dict[str, object] = {}
        self.links: Dict[FrozenSet[str], PhysLink] = {}
        self.node_up: Dict[str, bool] = {}
        self._q: List[Tuple[float, int, str, Envelope]] = []
        self._seq = 0
        self._tx_bytes: Dict[Tuple[FrozenSet[str], int], float] = {}
        self.counters = {"tx": 0, "rx": 0, "lost": 0, "over_capacity": 0, "no_link": 0, "bytes": 0}

    def add_node(self, node) -> None:
        self.nodes[node.id] = node
        self.node_up[node.id] = True
        node.net = self

    def add_link(self, a: str, b: str, **kw) -> PhysLink:
        l = PhysLink(a, b, **kw)
        self.links[lk(a, b)] = l
        return l

    def set_link(self, a: str, b: str, up: bool) -> None:
        self.links[lk(a, b)].up = up

    def kill_node(self, n: str) -> None:
        self.node_up[n] = False

    def revive_node(self, n: str) -> None:
        self.node_up[n] = True

    def physical_neighbors(self, n: str, t: float) -> List[str]:
        out = []
        for key, l in self.links.items():
            if n in key and l.active(t):
                other = next(iter(key - {n}))
                if self.node_up.get(other, False):
                    out.append(other)
        return sorted(out)

    def transmit(self, src: str, nxt: str, env: Envelope) -> bool:
        """Put ``env`` on the wire src->nxt. Returns True if it left the radio."""
        now = self.clock.now()
        if not self.node_up.get(src, False):
            return False
        l = self.links.get(lk(src, nxt))
        if l is None or not l.active(now) or not self.node_up.get(nxt, False):
            self.counters["no_link"] += 1
            return False
        key = (lk(src, nxt), int(now))
        used = self._tx_bytes.get(key, 0.0) + env.size_bytes()
        if used > l.capacity_Bps:
            self.counters["over_capacity"] += 1
            return False
        self._tx_bytes[key] = used
        self.counters["tx"] += 1
        self.counters["bytes"] += env.size_bytes()
        if self.rng.random() < l.loss:
            self.counters["lost"] += 1
            return True                    # sender thinks it left; the wire dropped it
        self._seq += 1
        e = copy.deepcopy(env)
        object.__setattr__(e, "_prev_hop", src)
        heapq.heappush(self._q, (now + l.latency_s, self._seq, nxt, e))
        return True

    def deliver_due(self) -> int:
        now = self.clock.now()
        n = 0
        while self._q and self._q[0][0] <= now:
            _, _, dst, env = heapq.heappop(self._q)
            if self.node_up.get(dst, False):
                self.nodes[dst].receive(env, env._prev_hop)   # type: ignore[attr-defined]
                self.counters["rx"] += 1
                n += 1
        return n

    def components(self, t: Optional[float] = None) -> List[List[str]]:
        t = self.clock.now() if t is None else t
        seen, comps = set(), []
        for n in sorted(self.nodes):
            if n in seen or not self.node_up.get(n, False):
                continue
            stack, comp = [n], []
            seen.add(n)
            while stack:
                x = stack.pop()
                comp.append(x)
                for y in self.physical_neighbors(x, t):
                    if y not in seen:
                        seen.add(y)
                        stack.append(y)
            comps.append(sorted(comp))
        return comps

    def has_path(self, a: str, b: str) -> bool:
        return any(a in c and b in c for c in self.components())
