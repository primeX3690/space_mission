"""SG-04 eclipse / low-battery behaviour."""
import unittest
from mesh_ref.clock import SimClock
from mesh_ref.eventlog import EventLog
from mission_management.task_model import Task
from space_grid_os.admission_control import AdmissionController, ADMIT, DEFER, REJECT
from space_grid_os.policy_audit import PolicyAudit
from space_grid_os.power_budget import project_soc
from space_grid_os.resource_registry import ResourceRegistry
from space_grid_os.resource_state import ResourceState
from space_grid_os.task_priority import PriorityPolicy


def rig(**kw):
    clk = SimClock(0); log = EventLog(clk)
    reg = ResourceRegistry(); rs = ResourceState(node="N", t=0.0, **kw); reg.add(rs)
    return rs, reg, AdmissionController(reg, PriorityPolicy(), PolicyAudit(log)), log


class TestPower(unittest.TestCase):
    def test_sunlit_charges_eclipse_discharges(self):
        rs = ResourceState(node="N", battery_wh=50, battery_capacity_wh=100, solar_w=60, base_load_w=20)
        self.assertGreater(project_soc(rs, [], 0.0, 0.0, 600)[1][-1][1], 0.5)
        rs.eclipses = [(0, 600)]
        self.assertLess(project_soc(rs, [], 0.0, 0.0, 600)[1][-1][1], 0.5)

    def test_matches_hand_calculation(self):
        rs = ResourceState(node="N", battery_wh=100, battery_capacity_wh=100, solar_w=0, base_load_w=36, eclipses=[(0, 1e9)])
        m, _ = project_soc(rs, [], 0.0, 0.0, 3600, step_s=60)
        self.assertAlmostEqual(m, 1 - (36 / 0.95) / 100, places=6)

    def test_battery_never_exceeds_capacity_or_goes_negative(self):
        rs = ResourceState(node="N", battery_wh=100, battery_capacity_wh=100, solar_w=500, base_load_w=1)
        self.assertTrue(all(0.0 <= s <= 1.0 for _, s in project_soc(rs, [], 0.0, 0.0, 3600)[1]))

    def test_projection_cost_is_bounded_for_very_long_tasks(self):
        rs = ResourceState(node="N")
        _, tr = project_soc(rs, [], 0.0, 0.0, 1e9)
        self.assertLessEqual(len(tr), 800)

    def test_deferrable_task_deferred_in_eclipse_low_battery_with_retry_after_sunlight(self):
        rs, reg, adm, _ = rig(battery_wh=40, battery_capacity_wh=100, solar_w=60, base_load_w=20, eclipses=[(0.0, 1500.0)])
        d = adm.evaluate(Task("t1", "DEFERRABLE", duration_s=600, power_w=30), "N", 0.0)
        self.assertEqual(d.verdict, DEFER); self.assertIn("power_reserve_violation", d.reasons); self.assertGreaterEqual(d.retry_at, 1500.0)

    def test_critical_admitted_when_deferrable_would_not(self):
        rs, reg, adm, _ = rig(battery_wh=30, battery_capacity_wh=100, solar_w=60, base_load_w=20, eclipses=[(0, 600)])
        self.assertEqual(adm.evaluate(Task("c", "CRITICAL", duration_s=300, power_w=10), "N", 0.0).verdict, ADMIT)
        self.assertNotEqual(adm.evaluate(Task("d", "DEFERRABLE", duration_s=300, power_w=10), "N", 0.0).verdict, ADMIT)

    def test_nothing_may_breach_hard_floor_even_critical(self):
        rs, reg, adm, _ = rig(battery_wh=3, battery_capacity_wh=100, solar_w=60, base_load_w=20, eclipses=[(0, 6000)])
        self.assertNotEqual(adm.evaluate(Task("c", "CRITICAL", duration_s=600, power_w=20), "N", 0.0).verdict, ADMIT)

    def test_power_infeasible_everywhere_is_reject_not_defer(self):
        rs, reg, adm, _ = rig(battery_wh=100, solar_w=30, base_load_w=25)
        d = adm.evaluate(Task("t", "NORMAL", duration_s=20000, power_w=40), "N", 0.0)
        self.assertEqual(d.verdict, REJECT); self.assertIn("power_infeasible", d.reasons)

    def test_running_allocations_count_against_budget(self):
        rs, reg, adm, _ = rig(battery_wh=100, solar_w=60, base_load_w=20, eclipses=[(0, 3600)])
        t1 = Task("a", "NORMAL", duration_s=3000, power_w=15)
        self.assertEqual(adm.evaluate(t1, "N", 0.0).verdict, ADMIT)
        adm.commit(t1, "N", 0.0)
        self.assertNotEqual(adm.evaluate(Task("b", "NORMAL", duration_s=3000, power_w=40), "N", 0.0).verdict, ADMIT)


if __name__ == "__main__":
    unittest.main()
