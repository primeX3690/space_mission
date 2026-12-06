"""Physics access layer: C++ engine via ctypes when built, numpy reference otherwise. Both back-ends implement the same
small API and are cross-validated in tests/physics, so the fallback is trustworthy and the C++ build is checked against
an independent implementation."""
from __future__ import annotations

import ctypes
import math
import os
from typing import List, Optional, Sequence, Tuple

import numpy as np

MU = 3.986004418e14
RE = 6378137.0
J2 = 1.08262668e-3
ABI_MAJOR = 1


def _find_lib() -> Optional[str]:
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.environ.get("ASTRO_CAPI_LIB", ""), os.path.join(here, "..", "build", "libastro_capi.so"),
              os.path.join(here, "..", "build", "libastro_capi.dylib"), os.path.join(here, "..", "build", "astro_capi.dll")):
        if p and os.path.exists(p):
            return os.path.abspath(p)
    return None


class _Cpp:
    name = "cpp"

    def __init__(self, path: str):
        self.lib = ctypes.CDLL(path)
        L = self.lib
        L.astro_abi_major.restype = ctypes.c_int
        if L.astro_abi_major() != ABI_MAJOR:
            raise RuntimeError(f"ABI mismatch: lib {L.astro_abi_major()} vs python {ABI_MAJOR}")
        d = ctypes.POINTER(ctypes.c_double)
        L.astro_propagate_rk4.argtypes = [d, ctypes.c_double, ctypes.c_double, ctypes.c_int, ctypes.c_double, d]
        L.astro_propagate_dopri.argtypes = [d, ctypes.c_double, ctypes.c_int, ctypes.c_double, ctypes.c_double, ctypes.c_double, d]
        L.astro_illumination.argtypes = [d, d, d]
        L.astro_line_of_sight.argtypes = [d, d, ctypes.c_double, ctypes.POINTER(ctypes.c_int)]
        L.astro_sun_eci.argtypes = [ctypes.c_double, d]
        L.astro_gmst.argtypes = [ctypes.c_double, d]
        L.astro_julian_date.argtypes = [ctypes.c_int] * 5 + [ctypes.c_double, d]
        L.astro_elements_to_state.argtypes = [d, d]
        L.astro_state_to_elements.argtypes = [d, d]

    @staticmethod
    def _a(v: Sequence[float]):
        return (ctypes.c_double * len(v))(*v)

    @staticmethod
    def _chk(rc: int, fn: str):
        if rc != 0:
            raise RuntimeError(f"{fn} failed with code {rc}")

    def propagate(self, s, dt, max_step=10.0, j2=True) -> np.ndarray:
        out = (ctypes.c_double * 6)()
        self._chk(self.lib.astro_propagate_rk4(self._a(s), dt, max_step, 1 if j2 else 0, 0.0, out), "propagate")
        return np.array(out[:])

    def propagate_adaptive(self, s, dt, j2=True, rtol=1e-11, atol=1e-6) -> np.ndarray:
        out = (ctypes.c_double * 6)()
        self._chk(self.lib.astro_propagate_dopri(self._a(s), dt, 1 if j2 else 0, 0.0, rtol, atol, out), "dopri")
        return np.array(out[:])

    def illumination(self, r, rs) -> float:
        out = ctypes.c_double()
        self._chk(self.lib.astro_illumination(self._a(r), self._a(rs), ctypes.byref(out)), "illum")
        return out.value

    def line_of_sight(self, a, b, grazing=100e3) -> bool:
        out = ctypes.c_int()
        self._chk(self.lib.astro_line_of_sight(self._a(a), self._a(b), grazing, ctypes.byref(out)), "los")
        return bool(out.value)

    def sun_eci(self, jd: float) -> np.ndarray:
        out = (ctypes.c_double * 3)()
        self._chk(self.lib.astro_sun_eci(jd, out), "sun")
        return np.array(out[:])

    def gmst(self, jd: float) -> float:
        out = ctypes.c_double()
        self._chk(self.lib.astro_gmst(jd, ctypes.byref(out)), "gmst")
        return out.value

    def elements_to_state(self, el) -> np.ndarray:
        out = (ctypes.c_double * 6)()
        self._chk(self.lib.astro_elements_to_state(self._a(el), out), "e2s")
        return np.array(out[:])


class _Py:
    """Independent numpy implementation (RK4 two-body + J2, conical shadow, Meeus sun)."""
    name = "numpy"

    @staticmethod
    def _acc(r: np.ndarray, j2: bool) -> np.ndarray:
        rn = np.linalg.norm(r)
        a = -MU * r / rn ** 3
        if j2:
            k = -1.5 * J2 * MU * RE ** 2 / rn ** 5
            z2 = 5 * r[2] ** 2 / rn ** 2
            a = a + k * np.array([r[0] * (1 - z2), r[1] * (1 - z2), r[2] * (3 - z2)])
        return a

    def propagate(self, s, dt, max_step=10.0, j2=True) -> np.ndarray:
        y = np.array(s, dtype=float)
        n = max(1, int(math.ceil(abs(dt) / max_step)))
        h = dt / n

        def f(y):
            return np.concatenate([y[3:], self._acc(y[:3], j2)])
        for _ in range(n):
            k1 = f(y); k2 = f(y + h / 2 * k1); k3 = f(y + h / 2 * k2); k4 = f(y + h * k3)
            y = y + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
        return y

    def propagate_adaptive(self, s, dt, j2=True, rtol=1e-11, atol=1e-6) -> np.ndarray:
        return self.propagate(s, dt, 5.0, j2)

    def illumination(self, r, rs) -> float:
        r = np.asarray(r, float); rs = np.asarray(rs, float)
        to_sun = rs - r
        ds, de = np.linalg.norm(to_sun), np.linalg.norm(r)
        a = math.asin(min(1.0, 6.957e8 / ds)); b = math.asin(min(1.0, RE / de))
        c = math.acos(max(-1.0, min(1.0, float(np.dot(to_sun, -r)) / (ds * de))))
        if c >= a + b:
            return 1.0
        if c <= b - a:
            return 0.0
        if c <= a - b:
            return 1.0 - b * b / (a * a)
        x = (c * c + a * a - b * b) / (2 * c)
        y = math.sqrt(max(0.0, a * a - x * x))
        area = a * a * math.acos(max(-1, min(1, x / a))) + b * b * math.acos(max(-1, min(1, (c - x) / b))) - c * y
        return 1.0 - area / (math.pi * a * a)

    def line_of_sight(self, a, b, grazing=100e3) -> bool:
        a = np.asarray(a, float); b = np.asarray(b, float)
        d = b - a
        dd = float(d @ d)
        t = 0.0 if dd == 0 else max(0.0, min(1.0, float(-a @ d) / dd))
        return float(np.linalg.norm(a + t * d)) > RE + grazing

    def sun_eci(self, jd: float) -> np.ndarray:
        T = (jd - 2451545.0) / 36525.0
        L0 = (280.46646 + 36000.76983 * T) % 360.0
        M = math.radians((357.52911 + 35999.05029 * T) % 360.0)
        C = (1.914602 - 0.004817 * T) * math.sin(M) + 0.019993 * math.sin(2 * M) + 0.000289 * math.sin(3 * M)
        lam = math.radians(L0 + C)
        e = 0.016708634 - 0.000042037 * T
        nu = M + math.radians(C)
        R = 1.000001018 * (1 - e * e) / (1 + e * math.cos(nu)) * 1.495978707e11
        eps = math.radians(23.439291 - 0.0130042 * T)
        return np.array([R * math.cos(lam), R * math.cos(eps) * math.sin(lam), R * math.sin(eps) * math.sin(lam)])

    def gmst(self, jd: float) -> float:
        T = (jd - 2451545.0) / 36525.0
        deg = 280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933 * T * T - T ** 3 / 38710000.0
        return math.radians(deg % 360.0)

    def elements_to_state(self, el) -> np.ndarray:
        a, e, i, O, w, nu = el
        p = a * (1 - e * e); r = p / (1 + e * math.cos(nu))
        rp = np.array([r * math.cos(nu), r * math.sin(nu)])
        k = math.sqrt(MU / p)
        vp = np.array([-k * math.sin(nu), k * (e + math.cos(nu))])
        cO, sO, ci, si, cw, sw = math.cos(O), math.sin(O), math.cos(i), math.sin(i), math.cos(w), math.sin(w)
        R = np.array([[cO * cw - sO * sw * ci, -cO * sw - sO * cw * ci],
                      [sO * cw + cO * sw * ci, -sO * sw + cO * cw * ci],
                      [sw * si, cw * si]])
        return np.concatenate([R @ rp, R @ vp])


def load(prefer_cpp: bool = True):
    if prefer_cpp:
        p = _find_lib()
        if p:
            try:
                return _Cpp(p)
            except Exception:
                pass
    return _Py()


def cpp_available() -> bool:
    return _find_lib() is not None


def circular_state(alt_m: float, inc_deg: float, raan_deg: float, phase_deg: float, eng=None) -> np.ndarray:
    eng = eng or load()
    return eng.elements_to_state([RE + alt_m, 0.0, math.radians(inc_deg), math.radians(raan_deg), 0.0, math.radians(phase_deg)])


class OrbitalScenario:
    """Walker-like constellation propagated once; yields contact windows and eclipse forecasts."""

    def __init__(self, planes: int, per_plane: int, alt_m: float = 550e3, inc_deg: float = 53.0, jd0: float = 2460000.5,
                 dt: float = 30.0, duration_s: float = 6000.0, engine=None, max_isl_range_m: float = 5_000e3):
        self.eng = engine or load()
        self.planes, self.per_plane = planes, per_plane
        self.ids = [f"S{p}{k}" for p in range(planes) for k in range(per_plane)]
        self.dt, self.duration, self.jd0, self.max_range = dt, duration_s, jd0, max_isl_range_m
        self.times = np.arange(0.0, duration_s + 1e-9, dt)
        self.pos = {n: np.zeros((len(self.times), 3)) for n in self.ids}
        for p in range(planes):
            for k in range(per_plane):
                phase = 360.0 * k / per_plane + 360.0 * p / (planes * per_plane)
                s = circular_state(alt_m, inc_deg, 360.0 * p / planes, phase, self.eng)
                for i in range(len(self.times)):
                    self.pos[f"S{p}{k}"][i] = s[:3]
                    s = self.eng.propagate(s, dt, 10.0, True)

    def contact_windows(self, a: str, b: str) -> List[Tuple[float, float]]:
        ok = [self.eng.line_of_sight(self.pos[a][i], self.pos[b][i]) and
              float(np.linalg.norm(self.pos[a][i] - self.pos[b][i])) <= self.max_range for i in range(len(self.times))]
        wins, start = [], None
        for i, v in enumerate(ok):
            if v and start is None:
                start = self.times[i]
            if not v and start is not None:
                wins.append((float(start), float(self.times[i])))
                start = None
        if start is not None:
            wins.append((float(start), float(self.times[-1] + self.dt)))
        return wins

    def eclipse_intervals(self, node: str) -> List[Tuple[float, float]]:
        out, start = [], None
        for i, t in enumerate(self.times):
            sun = self.eng.sun_eci(self.jd0 + t / 86400.0)
            dark = self.eng.illumination(self.pos[node][i], sun) < 0.5
            if dark and start is None:
                start = float(t)
            if not dark and start is not None:
                out.append((start, float(t)))
                start = None
        if start is not None:
            out.append((start, float(self.times[-1] + self.dt)))
        return out
