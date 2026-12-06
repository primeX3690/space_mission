"""SG-05 thermal admission."""
import math
import unittest
from mission_management.task_model import Task
from space_grid_os.admission_control import ADMIT, DEFER, REJECT
from space_grid_os.resource_state import ResourceState
from space_grid_os.thermal_budget import temp_after, peak_temp, time_to_cool
from tests.unit.test_power_budget import rig


class TestThermal(unittest.TestCase):
    def test_first_order_response_matches_closed_form(self):
        rs = ResourceState(node="N", temp_c=20, ambient_c=10, thermal_r_k_per_w=0.5, thermal_tau_s=600, base_load_w=0)
        tss = 10 + 0.5 * 40
        self.assertAlmostEqual(temp_after(rs, [], 40.0, 0.0, 600.0), tss + (20 - tss) * math.exp(-1), places=9)

    def test_peak_is_start_temperature_when_cooling(self):
        rs = ResourceState(node="N", temp_c=59, ambient_c=10, thermal_r_k_per_w=0.3, thermal_tau_s=900, base_load_w=5)
        self.assertEqual(peak_temp(rs, [], 5.0, 0.0, 600.0), 59.0)

    def test_time_to_cool_closed_form(self):
        rs = ResourceState(node="N", temp_c=59, ambient_c=10, thermal_r_k_per_w=0.3, thermal_tau_s=900)
        t = time_to_cool(rs, 10.0, 50.0)
        tss = 10 + 0.3 * 10
        self.assertAlmostEqual(tss + (59 - tss) * math.exp(-t / 900), 50.0, places=6)
        self.assertEqual(time_to_cool(rs, 1000.0, 50.0), float("inf"))

    def test_short_burst_ok_long_soak_blocked(self):
        rs, reg, adm, _ = rig(temp_c=45, temp_limit_c=60, ambient_c=10, thermal_r_k_per_w=0.5, thermal_tau_s=900,
                              base_load_w=10, solar_w=500, battery_wh=100)
        self.assertEqual(adm.evaluate(Task("s", "NORMAL", duration_s=60, power_w=1, heat_w=120), "N", 0.0).verdict, ADMIT)
        d = adm.evaluate(Task("l", "NORMAL", duration_s=3600, power_w=1, heat_w=120), "N", 0.0)
        self.assertIn(d.verdict, (DEFER, REJECT)); self.assertTrue(any("thermal" in r for r in d.reasons))

    def test_lower_priority_gets_bigger_thermal_margin(self):
        rs, reg, adm, _ = rig(temp_c=40, temp_limit_c=60, ambient_c=10, thermal_r_k_per_w=0.5, thermal_tau_s=100,
                              base_load_w=5, solar_w=500, battery_wh=100)
        self.assertEqual(adm.evaluate(Task("h", "CRITICAL", duration_s=2000, power_w=1, heat_w=90), "N", 0.0).verdict, ADMIT)
        self.assertNotEqual(adm.evaluate(Task("d", "DEFERRABLE", duration_s=2000, power_w=1, heat_w=90), "N", 0.0).verdict, ADMIT)

    def test_hot_node_blocks_until_cooldown_retry(self):
        rs, reg, adm, _ = rig(temp_c=59, temp_limit_c=60, ambient_c=10, thermal_r_k_per_w=0.3, thermal_tau_s=900,
                              base_load_w=5, solar_w=500, battery_wh=100)
        d = adm.evaluate(Task("x", "NORMAL", duration_s=600, power_w=1, heat_w=5), "N", 0.0)
        self.assertEqual(d.verdict, DEFER); self.assertGreater(d.retry_at, 0.0)


if __name__ == "__main__":
    unittest.main()
