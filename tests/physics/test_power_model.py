"""PHYS-06/07: power + thermal models validated through the C++ self-test and cross-checks."""
import ctypes
import os
import subprocess
import unittest
from sim_orchestrator import physics as ph

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = os.path.join(ROOT, "build", "physics_selftest" + (".exe" if os.name == "nt" else ""))


class TestPowerThermal(unittest.TestCase):
    @unittest.skipIf(not os.path.exists(EXE), "run `python tools/build_native.py` first")
    def test_cpp_selftest_passes(self):
        r = subprocess.run([EXE], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout); self.assertIn("SELFTEST OK", r.stdout)

    @unittest.skipIf(not ph.cpp_available(), "C++ library not built")
    def test_eps_step_energy_accounting_through_abi(self):
        L = ph.load().lib
        L.astro_eps_demo_step.argtypes = [ctypes.POINTER(ctypes.c_double), ctypes.c_double, ctypes.c_double, ctypes.c_double,
                                          ctypes.c_double, ctypes.POINTER(ctypes.c_double)]
        wh = ctypes.c_double(50.0); soc = ctypes.c_double()
        self.assertEqual(L.astro_eps_demo_step(ctypes.byref(wh), 100.0, 0.0, 20.0, 3600.0, ctypes.byref(soc)), 0)
        self.assertAlmostEqual(wh.value, 50.0 - 20.0 / 0.95, places=6); self.assertAlmostEqual(soc.value, wh.value / 100.0, places=9)
        self.assertEqual(L.astro_eps_demo_step(None, 100.0, 0.0, 20.0, 3600.0, ctypes.byref(soc)), -1)

    def test_python_power_budget_with_real_orbital_eclipse_forecast(self):
        from space_grid_os.power_budget import project_soc
        from space_grid_os.resource_state import ResourceState
        orb = ph.OrbitalScenario(1, 1, duration_s=6000, dt=30.0)
        ecl = orb.eclipse_intervals("S00")
        self.assertTrue(ecl)
        rs = ResourceState(node="S00", battery_wh=100, battery_capacity_wh=100, solar_w=70, base_load_w=25, eclipses=ecl)
        m, _ = project_soc(rs, [], 0.0, 0.0, 6000.0)
        self.assertLess(m, 1.0); self.assertGreater(m, 0.5)


if __name__ == "__main__":
    unittest.main()
