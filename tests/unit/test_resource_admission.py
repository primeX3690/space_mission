"""SG-02, SG-06, SG-07, SG-08: admission across compute, storage, bandwidth, payload."""
import unittest
from mission_management.task_model import Task
from space_grid_os.admission_control import ADMIT, DEFER, REJECT
from tests.unit.test_power_budget import rig


class TestAdmission(unittest.TestCase):
    def test_compute_busy_defers_until_running_task_ends(self):
        rs, reg, adm, _ = rig(cpu_total=2.0, solar_w=500)
        adm.commit(Task("a", "NORMAL", duration_s=100, cpu=1.5), "N", 0.0)
        d = adm.evaluate(Task("b", "NORMAL", duration_s=50, cpu=1.0), "N", 10.0)
        self.assertEqual(d.verdict, DEFER); self.assertIn("compute_busy", d.reasons); self.assertAlmostEqual(d.retry_at, 100.0)

    def test_task_larger_than_node_is_rejected_permanently(self):
        rs, reg, adm, _ = rig(cpu_total=2.0)
        d = adm.evaluate(Task("big", "NORMAL", cpu=5.0), "N", 0.0)
        self.assertEqual(d.verdict, REJECT); self.assertIn("exceeds_node_compute", d.reasons)

    def test_storage_full(self):
        rs, reg, adm, _ = rig(storage_total_mb=1000, solar_w=500)
        rs.storage_used_mb = 900
        d = adm.evaluate(Task("s", "NORMAL", storage_mb=200), "N", 0.0)
        self.assertEqual(d.verdict, DEFER); self.assertIn("storage_full", d.reasons)

    def test_payload_capability_and_permission(self):
        rs, reg, adm, _ = rig(solar_w=500)
        rs.payload_caps = {"sar"}; rs.permissions = {"sar_tasking"}
        t = Task("p", "NORMAL", payload_caps={"sar"}, permissions={"sar_tasking"})
        self.assertEqual(adm.evaluate(t, "N", 0.0).verdict, ADMIT)
        self.assertIn("missing_capability:ir", adm.evaluate(Task("p2", "NORMAL", payload_caps={"ir"}), "N", 0.0).reasons)
        self.assertEqual(adm.evaluate(Task("p3", "NORMAL", payload_caps={"sar"}, permissions={"export_raw"}), "N", 0.0).verdict, REJECT)
        self.assertEqual(adm.evaluate(t, "N", 0.0, geometry_ok=False).verdict, REJECT)

    def test_bandwidth_reserved_for_critical_cannot_be_taken_by_low_priority(self):
        rs, reg, adm, _ = rig(downlink_bps=1_000_000, solar_w=500)
        d = adm.evaluate(Task("low", "DEFERRABLE", bw_bps=800_000), "N", 0.0)
        self.assertEqual(d.verdict, DEFER); self.assertIn("bandwidth_budget", d.reasons)
        self.assertEqual(adm.evaluate(Task("low2", "DEFERRABLE", bw_bps=200_000), "N", 0.0).verdict, ADMIT)
        adm.commit(Task("low2", "DEFERRABLE", bw_bps=200_000), "N", 0.0)
        self.assertEqual(adm.evaluate(Task("tm", "CRITICAL", bw_bps=300_000), "N", 0.0).verdict, ADMIT)

    def test_stale_state_defers_non_critical_but_not_critical(self):
        rs, reg, adm, _ = rig(solar_w=500)
        rs.t = 0.0
        self.assertEqual(adm.evaluate(Task("n", "NORMAL"), "N", 1000.0).verdict, DEFER)
        self.assertEqual(adm.evaluate(Task("c", "CRITICAL"), "N", 1000.0).verdict, ADMIT)

    def test_non_active_node_never_admits(self):
        rs, reg, adm, _ = rig(solar_w=500)
        reg.status["N"] = "QUARANTINED"
        self.assertEqual(adm.evaluate(Task("c", "CRITICAL"), "N", 0.0).verdict, REJECT)

    def test_unmeetable_deadline_rejected(self):
        rs, reg, adm, _ = rig(solar_w=500)
        self.assertIn("deadline_unmeetable", adm.evaluate(Task("d", "NORMAL", duration_s=100, deadline=50), "N", 0.0).reasons)

    def test_every_decision_is_audited_with_all_reasons(self):
        rs, reg, adm, log = rig(cpu_total=1.0, storage_total_mb=100)
        adm.evaluate(Task("x", "NORMAL", cpu=0.9, storage_mb=95), "N", 0.0)
        rec = log.of_kind("audit.admission")[-1]
        self.assertEqual(rec["data"]["task"], "x"); self.assertIn("reasons", rec["data"]); self.assertEqual(rec["req"], "SG-02")


if __name__ == "__main__":
    unittest.main()
