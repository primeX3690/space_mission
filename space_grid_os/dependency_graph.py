"""Task/service/resource dependency graph (SG-09)."""
from __future__ import annotations

from typing import Dict, Iterable, List, Set


class DependencyGraph:
    def __init__(self):
        self._deps: Dict[str, Set[str]] = {}
        self._rdeps: Dict[str, Set[str]] = {}

    def add(self, item: str, depends_on: Iterable[str] = ()) -> None:
        depends_on = list(depends_on)
        self._deps.setdefault(item, set())
        self._rdeps.setdefault(item, set())
        for d in depends_on:
            self._deps[item].add(d)
            self._deps.setdefault(d, set())
            self._rdeps.setdefault(d, set()).add(item)
        if self.has_cycle():
            for d in depends_on:
                self._deps[item].discard(d)
                self._rdeps[d].discard(item)
            raise ValueError(f"dependency cycle introduced by {item} -> {depends_on}")

    def remove(self, item: str) -> None:
        for d in self._deps.pop(item, set()):
            self._rdeps.get(d, set()).discard(item)
        for r in self._rdeps.pop(item, set()):
            self._deps.get(r, set()).discard(item)

    def dependencies(self, item: str) -> Set[str]:
        return set(self._deps.get(item, ()))

    def dependants(self, item: str) -> Set[str]:
        """Transitive dependants (everything that breaks if ``item`` fails)."""
        out: Set[str] = set()
        stack = [item]
        while stack:
            x = stack.pop()
            for r in self._rdeps.get(x, ()):
                if r not in out:
                    out.add(r)
                    stack.append(r)
        return out

    def has_cycle(self) -> bool:
        color: Dict[str, int] = {}

        def visit(u: str) -> bool:
            color[u] = 1
            for v in self._deps.get(u, ()):
                if color.get(v, 0) == 1:
                    return True
                if color.get(v, 0) == 0 and visit(v):
                    return True
            color[u] = 2
            return False
        return any(color.get(n, 0) == 0 and visit(n) for n in list(self._deps))

    def topological_order(self) -> List[str]:
        indeg = {n: len(d) for n, d in self._deps.items()}
        ready = sorted(n for n, k in indeg.items() if k == 0)
        out: List[str] = []
        while ready:
            n = ready.pop(0)
            out.append(n)
            for r in sorted(self._rdeps.get(n, ())):
                indeg[r] -= 1
                if indeg[r] == 0:
                    ready.append(r)
            ready.sort()
        if len(out) != len(self._deps):
            raise ValueError("cycle")
        return out
