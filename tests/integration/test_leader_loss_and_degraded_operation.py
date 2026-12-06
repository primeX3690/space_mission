"""ZG-12 leader loss, ZG-15 degraded operation, ZG-11 stale authority."""
import unittest
from sim_orchestrator.harness import Constellation


class TestLeaderLoss(unittest.TestCase):
    def test_leader_failure_triggers_safe_reelection_with_higher_term(self):
        c = Constellation(3, 4, seed=21); c.settle(45)
        leader = c.nodes["S01"].election.leader_at(c.clock.now()); term0 = c.nodes["S01"].election.term_at(c.clock.now())
        self.assertIsNotNone(leader)
        c.kill(leader)
        alive = [n for n in c.ids if n != leader]
        t = c.run_until(lambda: len({c.nodes[n].election.leader_at(c.clock.now()) for n in alive}) == 1
                        and c.nodes[alive[0]].election.leader_at(c.clock.now()) not in (None, leader), 60)
        self.assertIsNotNone(t); self.assertLessEqual(t, 30.0)
        self.assertGreater(c.nodes[alive[0]].election.term_at(c.clock.now()), term0); self.assertIn("ZG-12", c.log.requirements_covered())

    def test_leaderless_operation_local_safety_and_data_plane_unaffected(self):
        c = Constellation(3, 4, seed=22); c.settle(45)
        for n in c.nodes.values():
            n.cfg.leader_eligible = False
        c.run(60)
        self.assertTrue(all(n.election.leader_at(c.clock.now()) is None for n in c.nodes.values()))
        m = c.nodes["S00"].send_data("S23", {"x": 1}); c.run(5)
        self.assertIn(m, c.nodes["S23"].delivered)
        self.assertTrue(c.nodes["S00"].can_exercise("LOCAL")[0])
        ok, why = c.nodes["S00"].can_exercise("EXCLUSIVE"); self.assertFalse(ok); self.assertEqual(why, "no_leader")
        self.assertTrue(c.nodes["S00"].autonomy.authorize("emit_beacon", c.clock.now())[0])

    def test_stale_peer_status_expires(self):
        c = Constellation(3, 4, seed=23); c.settle(40)
        c.kill("S11"); c.run(20)
        self.assertNotIn("S11", c.nodes["S10"].neighbors); self.assertTrue(all("S11" not in nb for nb in c.nodes["S10"]._graph(c.clock.now()).values()))

    def test_no_election_storm_after_leader_loss(self):
        c = Constellation(3, 4, seed=24); c.settle(45)
        leader = c.nodes["S02"].election.leader_at(c.clock.now())
        n0 = len(c.log.of_kind("leader.claim"))
        c.kill(leader); c.run(40)
        self.assertLessEqual(len({r["data"]["term"] for r in c.log.of_kind("leader.claim")[n0:]}), 2)


class TestDegradedOperation(unittest.TestCase):
    def test_priority_data_preserved_under_capacity_squeeze_and_no_guarantee_claimed(self):
        c = Constellation(2, 3, seed=25, link_kw={"capacity_Bps": 3000.0}); c.settle(30)
        crit, junk = {}, {}
        for i in range(60):
            crit[c.nodes["S00"].send_data("S12", {"t": i}, priority="CRITICAL", ttl=120)] = 1
            for _ in range(8):
                junk[c.nodes["S00"].send_data("S12", {"pad": "z" * 150}, priority="DEFERRABLE", ttl=8)] = 1
            c.run(1)
        c.run(60)
        d = c.nodes["S12"].delivered
        r_crit = sum(m in d for m in crit) / len(crit); r_junk = sum(m in d for m in junk) / len(junk)
        self.assertGreater(c.net.counters["over_capacity"], 0); self.assertGreater(r_crit, r_junk); self.assertLess(r_junk, 1.0)


if __name__ == "__main__":
    unittest.main()
