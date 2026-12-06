"""PHYS-03/04: eclipse fraction, shadow geometry, sun position, LOS, GMST."""
import math
import unittest
import numpy as np
from sim_orchestrator import physics as ph

PY = ph._Py()
CPP = ph.load() if ph.cpp_available() else None
ENGINES = [e for e in (PY, CPP) if e is not None]
RE = ph.RE


def analytic_fraction(h, beta):
    x = math.sqrt(h * h + 2 * RE * h) / ((RE + h) * math.cos(beta))
    return 0.0 if x >= 1 else math.acos(x) / math.pi


class TestEclipse(unittest.TestCase):
    def test_fraction_matches_analytic_for_each_engine(self):
        h = 500e3
        sun = np.array([1.495978707e11, 0, 0])
        for eng in ENGINES:
            s = eng.elements_to_state([RE + h, 0, 0, 0, 0, 0])
            T = 2 * math.pi * math.sqrt((RE + h) ** 3 / ph.MU)
            n = 1800; dark = 0
            for k in range(n):
                dark += eng.illumination(eng.propagate(s, T * k / n, 10.0, False)[:3], sun) < 0.5
            self.assertAlmostEqual(dark / n, analytic_fraction(h, 0.0), delta=0.006, msg=eng.name)

    def test_umbra_penumbra_and_full_sun(self):
        sun = np.array([1.495978707e11, 0, 0])
        for eng in ENGINES:
            self.assertEqual(eng.illumination([-(RE + 4e5), 0, 0], sun), 0.0)
            self.assertEqual(eng.illumination([RE + 4e5, 0, 0], sun), 1.0)
            vals = [eng.illumination([-(RE + 4e5) * math.cos(t), (RE + 4e5) * math.sin(t), 0], sun) for t in np.linspace(0.0, math.pi / 2, 20000)]
            self.assertTrue(any(0.0 < v < 1.0 for v in vals), eng.name)

    def test_high_beta_orbit_never_eclipsed(self):
        self.assertEqual(analytic_fraction(500e3, math.radians(80)), 0.0)

    def test_sun_position_equinox_and_solstice(self):
        for eng in ENGINES:
            s = eng.sun_eci(2460389.5 + 0.1292)           # 2024-03-20 03:06 UT
            self.assertLess(abs(math.degrees(math.asin(s[2] / np.linalg.norm(s)))), 0.3)
            w = eng.sun_eci(2460665.5 + 0.389)            # 2024-12-21 09:20 UT
            self.assertAlmostEqual(math.degrees(math.asin(w[2] / np.linalg.norm(w))), -23.44, delta=0.1)

    def test_gmst_at_j2000(self):
        for eng in ENGINES:
            self.assertAlmostEqual(math.degrees(eng.gmst(2451545.0)), 280.46061837, places=5)

    def test_line_of_sight_cases(self):
        r = RE + 500e3
        for eng in ENGINES:
            self.assertFalse(eng.line_of_sight([r, 0, 0], [-r, 0, 0]))
            self.assertTrue(eng.line_of_sight([r, 0, 0], [r * math.cos(.2), r * math.sin(.2), 0]))

    @unittest.skipIf(CPP is None, "C++ library not built")
    def test_engines_agree(self):
        sun = PY.sun_eci(2460000.5); self.assertLess(np.linalg.norm(sun - CPP.sun_eci(2460000.5)), 1.0)
        s = PY.elements_to_state([RE + 5e5, 0.001, 1.0, 0.1, 0.2, 0.3])
        self.assertAlmostEqual(PY.illumination(s[:3], sun), CPP.illumination(s[:3], sun), places=9)
        el = [RE + 5e5, .01, 1.0, .1, .2, .3]
        self.assertLess(np.linalg.norm(PY.elements_to_state(el) - CPP.elements_to_state(el)), 1e-6)


if __name__ == "__main__":
    unittest.main()
