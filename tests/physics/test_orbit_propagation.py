"""PHYS-01: orbit propagation vs analytic references, numpy vs C++ cross-check."""
import math
import unittest
import numpy as np
from sim_orchestrator import physics as ph

PY = ph._Py()
CPP = ph.load() if ph.cpp_available() else None
MU, RE = ph.MU, ph.RE


def energy(s): return 0.5 * s[3:] @ s[3:] - MU / np.linalg.norm(s[:3])


class TestPropagation(unittest.TestCase):
    def test_numpy_period_closure_two_body(self):
        a = RE + 500e3
        s0 = PY.elements_to_state([a, 0, 0.9, 0.3, 0, 0])
        s1 = PY.propagate(s0, 2 * math.pi * math.sqrt(a ** 3 / MU), 10.0, j2=False)
        self.assertLess(np.linalg.norm(s1[:3] - s0[:3]), 50.0)

    def test_energy_conservation_two_body_eccentric(self):
        a = 8000e3
        s0 = PY.elements_to_state([a, 0.2, 0.5, 1.0, 0.7, 0.3])
        s1 = PY.propagate(s0, 3 * 2 * math.pi * math.sqrt(a ** 3 / MU), 5.0, j2=False)
        self.assertLess(abs(energy(s1) / energy(s0) - 1), 1e-8)

    def test_j2_nodal_regression_matches_analytic(self):
        a, inc = RE + 700e3, math.radians(98.2)
        s0 = PY.elements_to_state([a, 0, inc, 1.0, 0, 0])
        T = 2 * math.pi * math.sqrt(a ** 3 / MU)
        s1 = PY.propagate(s0, 10 * T, 10.0, j2=True)
        raan = lambda s: (lambda h: math.atan2(h[0], -h[1]))(np.cross(s[:3], s[3:]))
        d = (raan(s1) - raan(s0) + math.pi) % (2 * math.pi) - math.pi
        theory = -1.5 * ph.J2 * math.sqrt(MU / a ** 3) * (RE / a) ** 2 * math.cos(inc)
        self.assertLess(abs(d / (10 * T) / theory - 1), 0.02)

    @unittest.skipIf(CPP is None, "C++ library not built: run `python tools/build_native.py`")
    def test_cpp_matches_numpy_after_one_orbit(self):
        s0 = PY.elements_to_state([RE + 550e3, 0.001, 0.93, 0.5, 0.2, 1.0])
        a = PY.propagate(s0, 5700, 10.0, True); b = CPP.propagate(s0, 5700, 10.0, True)
        self.assertLess(np.linalg.norm(a[:3] - b[:3]), 1e-3)
        self.assertLess(np.linalg.norm(b[:3] - CPP.propagate_adaptive(s0, 5700, True)[:3]), 5.0)

    @unittest.skipIf(CPP is None, "C++ library not built")
    def test_cpp_input_validation_returns_error_codes(self):
        with self.assertRaises(RuntimeError): CPP.propagate([float("nan")] * 6, 10.0)
        with self.assertRaises(RuntimeError): CPP.propagate([RE + 5e5, 0, 0, 0, 7600, 0], 10.0, max_step=-1.0)
        with self.assertRaises(RuntimeError): CPP.elements_to_state([RE, 1.5, 0, 0, 0, 0])


if __name__ == "__main__":
    unittest.main()
