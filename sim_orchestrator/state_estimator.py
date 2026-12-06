"""Scalar Kalman filter for resource telemetry (feeds SG-01 value + confidence)."""
from __future__ import annotations


class ScalarKalman:
    def __init__(self, x0: float, p0: float = 1.0, q: float = 1e-4, r: float = 1e-2):
        self.x, self.p, self.q, self.r = x0, p0, q, r

    def update(self, z: float, dt: float = 1.0) -> float:
        self.p += self.q * dt                    # predict (random-walk model)
        k = self.p / (self.p + self.r)
        self.x += k * (z - self.x)
        self.p *= (1 - k)
        return self.x

    def confidence(self) -> float:
        """Posterior variance mapped to (0,1]: 1 = very certain."""
        return 1.0 / (1.0 + self.p / self.r)
