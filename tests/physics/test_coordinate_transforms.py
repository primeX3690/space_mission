"""PHYS-02: frame transforms, via the C ABI."""
import ctypes
import math
import unittest
from sim_orchestrator import physics as ph


@unittest.skipIf(not ph.cpp_available(), "C++ library not built: run `python tools/build_native.py`")
class TestFrames(unittest.TestCase):
    def setUp(self):
        self.L = ph.load().lib
        d = ctypes.POINTER(ctypes.c_double)
        self.L.astro_eci_to_ecef.argtypes = [d, ctypes.c_double, d]
        self.L.astro_ecef_to_geodetic.argtypes = [d, d]
        self.L.astro_elevation.argtypes = [d, d, d]

    @staticmethod
    def arr(v): return (ctypes.c_double * 3)(*v)

    def test_eci_to_ecef_rotation_by_gmst(self):
        out = (ctypes.c_double * 3)()
        self.assertEqual(self.L.astro_eci_to_ecef(self.arr([7e6, 0, 1e5]), math.pi / 2, out), 0)
        self.assertAlmostEqual(out[0], 0.0, places=6); self.assertAlmostEqual(out[1], -7e6, places=3); self.assertAlmostEqual(out[2], 1e5, places=6)

    def test_geodetic_equator_and_pole(self):
        out = (ctypes.c_double * 3)()
        self.assertEqual(self.L.astro_ecef_to_geodetic(self.arr([ph.RE + 500e3, 0, 0]), out), 0)
        self.assertAlmostEqual(out[0], 0.0, places=9); self.assertAlmostEqual(out[2], 500e3, places=3)
        self.assertEqual(self.L.astro_ecef_to_geodetic(self.arr([0, 0, 6356752.314245]), out), 0)     # WGS84 polar radius: regression for a NaN
        self.assertAlmostEqual(out[0], math.pi / 2, places=9); self.assertAlmostEqual(out[2], 0.0, delta=1e-3)

    def test_zenith_elevation(self):
        out = ctypes.c_double()
        self.assertEqual(self.L.astro_elevation(self.arr([ph.RE, 0, 0]), self.arr([ph.RE + 5e5, 0, 0]), ctypes.byref(out)), 0)
        self.assertAlmostEqual(out.value, math.pi / 2, places=9)

    def test_null_pointer_rejected_and_abi_version(self):
        self.assertEqual(self.L.astro_eci_to_ecef(None, 0.0, None), -1)
        self.assertEqual(self.L.astro_abi_major(), 1)


if __name__ == "__main__":
    unittest.main()
