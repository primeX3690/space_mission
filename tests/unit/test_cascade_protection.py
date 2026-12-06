"""SG-09, SG-11, SG-12, SG-13, SG-14, SG-15, SG-16 on the scheduler stack."""
import unittest
from mesh_ref.clock import SimClock
from mesh_ref.eventlog import EventLog
from mesh_ref.reconcile import Fenced
from mission_management.task_model import Task, RUNNING, DEFERRED, SHED
from space_grid_os.cascade_protection import NORMAL, GUARDED, TRIPPED
from space_grid_os.dependency_graph import DependencyGraph
from space_grid_os.lease_fencing import LeaseTable
from space_grid_os.resource_reconciliation import reconcile_ownership
from space_grid_os.retry_circuit_breaker import CircuitBreaker, RetryBudget, backoff_s, CLOSED, OPEN, HALF_OPEN
from space_grid_os.system import build_grid, make_states


def grid(n=4, **kw):
    clk = SimClock(0); log = EventLog(clk)
    return clk, log, build_grid(log, make_states(n, cpu_total=4.0, solar_w=500, battery_wh=100, **kw))


class TestBreakerAndBudget(unittest.TestCase):
    def test_breaker_state_machine(self):
        b = CircuitBreaker("x", failure_threshold=2, cooldown_s=10)
        self.assertTrue(b.allow(0)); b.failure(0); b.failure(1)
        self.assertEqual(b.state, OPEN); self.assertFalse(b.allow(5))
        self.assertTrue(b.allow(12)); self.assertEqual(b.state, HALF_OPEN); self.assertFalse(b.allow(12))
        b.failure(13); self.assertEqual(b.state, OPEN); self.assertEqual(b.cooldown, 20)
        self.assertTrue(b.allow(40)); b.success(40); self.assertEqual(b.state, CLOSED); self.assertEqual(b.cooldown, 10)

    def test_retry_budget_bounds_storm(self):
        rb = RetryBudget(per_minute=6, burst=3)
        self.assertEqual(sum(rb.take(0.0) for _ in range(50)), 3); self.assertEqual(rb.denied, 47)
        self.assertTrue(rb.take(11.0))

    def test_backoff_bounded(self):
        self.assertEqual([backoff_s(i) for i in (1, 2, 3, 10)], [5, 10, 20, 300])


class TestDependencyGraph(unittest.TestCase):
    def test_transitive_dependants_cycle_rejection_and_order(self):
        g = DependencyGraph()
        g.add("db"); g.add("api", ["db"]); g.add("ui", ["api"]); g.add("report", ["db", "ui"])
        self.assertEqual(g.dependants("db"), {"api", "ui", "report"})
        with self.assertRaises(ValueError):
            g.add("db", ["report"])
        self.assertEqual(g.dependencies("db"), set())
        order = g.topological_order()
        self.assertLess(order.index("db"), order.index("api")); self.assertLess(order.index("api"), order.index("ui"))


class TestLeaseFencing(unittest.TestCase):
    def test_stale_owner_fenced_after_reassignment(self):
        lt = LeaseTable()
        l1 = lt.acquire("payload1", "A", 0, 10)
        self.assertIsNone(lt.acquire("payload1", "B", 5, 10))
        l2 = lt.acquire("payload1", "B", 11, 10)
        self.assertGreater(l2.token, l1.token)
        self.assertFalse(lt.validate("payload1", l1.token)[0]); self.assertTrue(lt.validate("payload1", l2.token)[0])
        self.assertFalse(lt.renew("payload1", "A", l1.token, 12, 10))

    def test_ownership_merge_after_heal(self):
        merged, stops = reconcile_ownership({"t": Fenced("A", 1, (1.0, 0, "A"))}, {"t": Fenced("B", 2, (0.5, 0, "B"))})
        self.assertEqual(merged["t"].owner, "B"); self.assertEqual(stops[0]["stop_on"], "A")


class TestSchedulerFailureHandling(unittest.TestCase):
    def test_reassign_only_after_lease_expiry(self):
        clk, log, g = grid(3)
        t = Task("t1", "HIGH", duration_s=5000, cpu=1.0); g.scheduler.submit(t, 0); g.scheduler.place(t, 0)
        owner = t.owner
        g.recovery.on_fault(owner, 10.0, "UNREACHABLE", 0.4)
        self.assertEqual(g.recovery.tick(10.0), [])
        self.assertEqual(t.owner, owner)
        self.assertEqual(g.recovery.tick(70.0), ["t1"]); self.assertNotEqual(t.owner, owner); self.assertGreater(t.token, 1)
        self.assertFalse(g.scheduler.stale_action("t1", 1)); self.assertEqual(g.scheduler.stats.stale_token_rejected, 1)

    def test_default_lease_renewal_skips_down_nodes(self):
        clk, log, g = grid(2)
        t = Task("t1", "HIGH", duration_s=5000, cpu=1.0); g.scheduler.submit(t, 0); g.scheduler.place(t, 0)
        g.registry.status[t.owner] = "DOWN"
        g.scheduler.step(50.0)
        self.assertIsNotNone(g.leases.holder("t1", 59.0)); self.assertIsNone(g.leases.holder("t1", 61.0))

    def test_dependants_stop_when_dependency_stops_and_restart_after(self):
        clk, log, g = grid(2)
        db = Task("db", "HIGH", duration_s=9999, cpu=0.5); api = Task("api", "NORMAL", duration_s=9999, cpu=0.5, depends_on=["db"])
        g.scheduler.submit(db, 0); g.scheduler.submit(api, 0); g.scheduler.place(db, 0); g.scheduler.place(api, 0)
        self.assertEqual(api.state, RUNNING)
        g.scheduler.stop(db, 5, "test", DEFERRED); g.scheduler.step(6)
        self.assertEqual(api.state, DEFERRED)
        g.scheduler.place(db, 7); g.scheduler.step(30)
        self.assertEqual(api.state, RUNNING)

    def test_critical_preempts_lower_priority_by_shedding(self):
        clk, log, g = grid(1)
        lows = [Task(f"l{i}", "DEFERRABLE", duration_s=9999, cpu=1.0) for i in range(2)]
        for t in lows: g.scheduler.submit(t, 0); g.scheduler.place(t, 0)
        norm = Task("n", "NORMAL", duration_s=9999, cpu=1.0); g.scheduler.submit(norm, 0); g.scheduler.place(norm, 0)
        crit = Task("c", "CRITICAL", duration_s=9999, cpu=3.0); g.scheduler.submit(crit, 1); g.scheduler.place(crit, 1)
        self.assertEqual(crit.state, RUNNING); self.assertEqual({t.state for t in lows}, {SHED}); self.assertTrue(log.of_kind("audit.shed"))

    def test_critical_never_shed_for_anyone(self):
        clk, log, g = grid(1)
        c = Task("c", "CRITICAL", duration_s=9999, cpu=3.8); g.scheduler.submit(c, 0); g.scheduler.place(c, 0)
        h = Task("h", "HIGH", duration_s=9999, cpu=1.0); g.scheduler.submit(h, 0); g.scheduler.place(h, 0)
        self.assertEqual(c.state, RUNNING); self.assertNotEqual(h.state, RUNNING)

    def test_degradation_levels_with_hysteresis(self):
        clk, log, g = grid(1)
        for i in range(5):
            t = Task(f"d{i}", "DEFERRABLE", duration_s=9999, cpu=0.5); g.scheduler.submit(t, 0); g.scheduler.place(t, 0)
        g.degradation.evaluate(1); self.assertEqual(g.degradation.level, 0)
        n = Task("n", "NORMAL", duration_s=9999, cpu=0.5); g.scheduler.submit(n, 0); g.scheduler.place(n, 0)
        c = Task("c", "CRITICAL", duration_s=9999, cpu=0.7); g.scheduler.submit(c, 0); g.scheduler.place(c, 0)
        g.degradation.evaluate(2); self.assertGreaterEqual(g.degradation.level, 1)

    def test_cascade_state_machine_and_migration_freeze(self):
        clk, log, g = grid(6)
        c = g.cascade
        self.assertEqual(c.note_failure(0, "S00"), NORMAL); self.assertEqual(c.note_failure(10, "S01"), GUARDED)
        c.note_failure(20, "S02"); self.assertEqual(c.note_failure(30, "S03"), TRIPPED)
        ok, why = c.allow_migration(Task("x", "NORMAL"), 31)
        self.assertFalse(ok); self.assertEqual(why, "cascade_tripped"); self.assertTrue(c.allow_migration(Task("y", "CRITICAL"), 31)[0])
        c.tick(31 + c.quiet + 1); self.assertEqual(c.state, GUARDED)
        c.tick(31 + 2 * c.quiet + 3); self.assertEqual(c.state, NORMAL)

    def test_containment_storm_isolates_source(self):
        clk, log, g = grid(2)
        for _ in range(500):
            g.containment.allow_message("S01", 0.0)
        self.assertIn("S01", g.containment.isolated); self.assertEqual(g.registry.status["S01"], "QUARANTINED")
        self.assertFalse(g.containment.allow_message("S01", 100.0)); self.assertTrue(g.containment.allow_message("S00", 100.0))

    def test_staged_rejoin_and_rollback(self):
        clk, log, g = grid(2)
        rj = g.rejoin
        g.registry.status["S01"] = "DOWN"; rj.begin("S01", 0.0)
        for i in range(3): rj.report("S01", i, True, "d", "d")
        self.assertEqual(rj.load_cap["S01"], 0.25); self.assertNotEqual(g.registry.status["S01"], "ACTIVE")
        rj.report("S01", 200, True, "bad", "d")
        self.assertEqual(g.registry.status["S01"], "QUARANTINED"); self.assertEqual(rj.load_cap["S01"], 0.0); self.assertEqual(rj.st["S01"].hold_mult, 2.0)
        rj.begin("S01", 300)
        for i in range(3): rj.report("S01", 300 + i, True, "d", "d")
        rj.report("S01", 430, True, "d", "d"); self.assertEqual(rj.load_cap["S01"], 0.5)
        rj.report("S01", 560, True, "d", "d"); self.assertEqual(g.registry.status["S01"], "ACTIVE")


if __name__ == "__main__":
    unittest.main()
