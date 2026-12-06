"""SG-01: resource state carries timestamp + confidence; estimator behaves."""
import math
import random
import unittest
from sim_orchestrator.state_estimator import ScalarKalman
from space_grid_os.resource_state import ResourceState


class TestState(unittest.TestCase):
    def test_confidence_decays_with_age(self):
        rs = ResourceState(node="N", t=100.0, confidence_tau_s=100.0)
        self.assertAlmostEqual(rs.confidence(100.0), 1.0); self.assertAlmostEqual(rs.confidence(200.0), math.exp(-1), places=9)
        self.assertLess(rs.confidence(1000.0), 1e-3)

    def test_kalman_reduces_noise_and_confidence_rises(self):
        rnd = random.Random(1)
        kf = ScalarKalman(0.0, p0=1.0, q=1e-6, r=0.04)
        c0 = kf.confidence()
        est = [kf.update(0.7 + rnd.gauss(0, 0.2)) for _ in range(300)]
        self.assertLess(abs(est[-1] - 0.7), 0.05); self.assertGreater(kf.confidence(), c0)

    def test_state_tracks_all_required_quantities(self):
        rs = ResourceState(node="N")
        for f in ("battery_wh", "cpu_total", "mem_total_mb", "storage_total_mb", "downlink_bps", "isl_bps", "temp_c", "payload_caps", "t"):
            self.assertTrue(hasattr(rs, f), f)


if __name__ == "__main__":
    unittest.main()
