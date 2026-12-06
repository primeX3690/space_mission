"""Link-state routing over a node's *local* LSDB (ZG-04, ZG-05). Deterministic Dijkstra (ties by node id)."""
from __future__ import annotations

import heapq
from typing import Dict, List, Optional, Set, Tuple

Graph = Dict[str, Dict[str, float]]


def build_graph(lsdb: Dict[str, dict], now: float, max_age_s: float, excluded: Optional[Set[str]] = None) -> Graph:
    """Keep only edges BOTH ends advertise (bidirectional check) from fresh LSAs, so one-sided stale claims
    cannot create phantom links."""
    excluded = excluded or set()
    fresh = {o: r for o, r in lsdb.items() if now - r["t_origin"] <= max_age_s and o not in excluded}
    g: Graph = {o: {} for o in fresh}
    for o, r in fresh.items():
        for n, cost in r["links"].items():
            if n in fresh and o in fresh[n]["links"]:
                g[o][n] = max(cost, fresh[n]["links"][o])
    return g


def shortest_path(g: Graph, src: str, dst: str) -> Optional[Tuple[float, List[str]]]:
    if src not in g or dst not in g:
        return None
    dist = {src: 0.0}
    prev: Dict[str, str] = {}
    pq = [(0.0, src)]
    done: Set[str] = set()
    while pq:
        d, u = heapq.heappop(pq)
        if u in done:
            continue
        done.add(u)
        if u == dst:
            break
        for v in sorted(g[u]):
            nd = d + g[u][v]
            if nd < dist.get(v, float("inf")) - 1e-12:
                dist[v] = nd
                prev[v] = u
                heapq.heappush(pq, (nd, v))
    if dst not in dist:
        return None
    path = [dst]
    while path[-1] != src:
        path.append(prev[path[-1]])
    return dist[dst], path[::-1]


def next_hop(g: Graph, src: str, dst: str, avoid: Optional[str] = None) -> Optional[str]:
    """First hop towards dst. ``avoid`` (the neighbour a packet just came from) is excluded as first hop
    (split horizon), removing two-node forwarding loops during reconvergence."""
    if avoid and src in g and avoid in g[src]:
        g = {k: dict(v) for k, v in g.items()}
        g[src].pop(avoid, None)
    r = shortest_path(g, src, dst)
    if r is None or len(r[1]) < 2:
        return None
    return r[1][1]


def components(g: Graph) -> List[List[str]]:
    seen: Set[str] = set()
    out = []
    for n in sorted(g):
        if n in seen:
            continue
        stack, comp = [n], []
        seen.add(n)
        while stack:
            x = stack.pop()
            comp.append(x)
            for y in g[x]:
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        out.append(sorted(comp))
    return out
