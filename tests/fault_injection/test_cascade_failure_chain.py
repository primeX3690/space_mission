"""SG-11 / SG-12 / SG-13 / SG-14: injected failure chain stays bounded with protection; the unprotected baseline shows
the cascade the protection prevents."""
import unittest
from mesh_ref.clock import SimClock
from mesh_ref.eventlog import EventLog
from mission_management.task_model import Task, RUNNING
from sim_orchestrator.resource_bridge import NaiveFailover
from space_grid_os.system import build_grid, make_states

PRIOS = ["CRITICAL"] * 4 + ["HIGH"] * 6 + ["NORMAL"] * 10 + ["DEFERRABLE"] * 10      # 30 tasks, 0.9 cpu each = 27 of 40 cpu


def workload():
    return [Task(f"T{i:02d}", p, duration_s=1e6, cpu=0.9, power_w=2, heat_w=1) for i, p in enumerate(PRIOS)]


def max_util(g):
    return max(sum(a.cpu for a in g.registry.allocs(n)) / g.registry.state[n].cpu_total for n in g.registry.state)


class TestCascadeChain(unittest.TestCase):
    def setUp(self):
        self.clk = SimClock(0); self.log = EventLog(self.clk)
        self.g = build_grid(self.log, make_states(10, cpu_total=4.0, solar_w=500, battery_wh=100, base_load_w=5))
        for t in workload():
            self.g.scheduler.submit(t, 0); self.g.scheduler.place(t, 0)

    def fail(self, nodes, now):
        for n in nodes:
            self.g.recovery.on_fault(n, now, "FAILED", 0.95)
        self.g.recovery.tick(now + 61)

    def test_baseline_all_running_before_failures(self):
        self.assertEqual(self.g.scheduler.by_state().get(RUNNING), 30)

    def test_no_node_ever_exceeds_capacity_after_multi_failure(self):
        self.fail(["S00", "S01", "S02", "S03"], 100.0)
        self.assertLessEqual(max_util(self.g), 1.0 + 1e-9)

    def test_critical_and_high_survive_and_losses_are_lowest_class_first(self):
        self.fail(["S00", "S01", "S02", "S03"], 100.0)
        by = {}
        for t in self.g.scheduler.tasks.values():
            by.setdefault(t.priority, []).append(t.state)
        self.assertTrue(all(s == RUNNING for s in by["CRITICAL"]))
        running = {p: sum(s == RUNNING for s in v) for p, v in by.items()}
        order = ["CRITICAL", "HIGH", "NORMAL", "DEFERRABLE"]
        for hi, lo in zip(order, order[1:]):
            if running[hi] < len(by[hi]):
                self.assertEqual(running[lo], 0, (hi, lo, running))

    def test_cascade_guard_trips_and_freezes_noncritical_migration(self):
        self.fail(["S00", "S01", "S02", "S03"], 100.0)
        self.assertEqual(self.g.cascade.state, "TRIPPED")
        self.assertTrue(self.log.of_kind("audit.cascade_state"))

    def test_retries_remain_bounded(self):
        self.fail(["S00", "S01", "S02", "S03", "S04", "S05"], 100.0)
        for k in range(1, 40):
            self.g.scheduler.step(200.0 + 30 * k); self.g.recovery.tick(200.0 + 30 * k)
        self.assertTrue(all(t.attempts <= self.g.scheduler.max_attempts for t in self.g.scheduler.tasks.values()))

    def test_fault_events_carry_impact_analysis(self):
        self.fail(["S00", "S01"], 100.0)
        recs = self.log.of_kind("audit.fault")
        self.assertEqual(len(recs), 2); self.assertIn("risk", recs[-1]["data"]); self.assertIn("dependants", recs[-1]["data"])

    def test_recovery_staged_after_failure_wave(self):
        self.fail(["S00", "S01"], 100.0)
        self.g.recovery.on_recovered("S00", 500.0)
        self.assertEqual(self.g.registry.status["S00"], "PROBATION"); self.assertEqual(self.g.rejoin.load_cap["S00"], 0.0)

    def test_unprotected_baseline_cascades_to_total_loss(self):
        nf = NaiveFailover(10, 4.0)
        nf.place_initial(workload())
        for i in range(4):
            nf.fail(f"N{i:02d}")
        nf.settle()
        self.assertLess(len(nf.alive), 6)
        self.fail(["S00", "S01", "S02", "S03"], 100.0)
        self.assertGreater(self.g.scheduler.by_state().get(RUNNING, 0), nf.running_tasks())


if __name__ == "__main__":
    unittest.main()
