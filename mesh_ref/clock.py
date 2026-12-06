"""Deterministic simulation clock (seconds, float) used by every module."""
from __future__ import annotations


class SimClock:
    def __init__(self, t0: float = 0.0):
        self._t = float(t0)

    def now(self) -> float:
        return self._t

    def advance(self, dt: float) -> float:
        if dt < 0:
            raise ValueError("clock cannot run backwards")
        self._t += dt
        return self._t

    def set(self, t: float) -> None:
        if t < self._t:
            raise ValueError("clock cannot run backwards")
        self._t = float(t)
