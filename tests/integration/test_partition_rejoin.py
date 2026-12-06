"""ZG-08, ZG-09, ZG-10, ZG-12, SG-10 partition behaviour and deterministic rejoin."""
import unittest
from collections import Counter
from sim_orchestrator.harness import Constellation

A = ["S00", "S01", "S02", "S03"]          # minority side (4 of 12)


class TestPartitionRejoin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = cls.c = Constellation(3, 4, seed=4)
        c.settle(45)
        cls.cut_t = c.clock.now()
        cls.cuts = c.partition(A)
        c.run(35)
        cls.during = {n: dict(pid=c.nodes[n].partition_id, minority=c.nodes[n].in_minority,
                              leader=c.nodes[n].election.leader_at(c.clock.now()), verdicts=dict(c.nodes[n].verdicts)) for n in c.ids}
        cls.auth_minor = c.nodes["S01"].can_exercise("EXCLUSIVE")
        cls.auth_major = c.nodes["S11"].can_exercise("EXCLUSIVE")
        cls.auth_minor_coord = c.nodes["S01"].can_exercise("COORDINATED")
        cls.auth_local = c.nodes["S01"].can_exercise("LOCAL")
        cls.crit = c.nodes["S01"].send_data("S21", {"x": 1}, priority="CRITICAL", ttl=900)
        cls.defer = c.nodes["S01"].send_data("S21", {"x": 2}, priority="DEFERRABLE", ttl=20)
        c.run(40)
        cls.stored_during = len(c.nodes["S01"].store)
        cls.delivered_during = cls.crit in c.nodes["S21"].delivered
        cls.heal_t = c.clock.now()
        c.heal(cls.cuts)
        leaders = lambda: {n.election.leader_at(c.clock.now()) for n in c.nodes.values()}
        cls.rejoin_s = c.run_until(lambda: len(leaders()) == 1 and None not in leaders(), 60)
        c.run(20)

    def test_two_partitions_detected_with_distinct_ids(self):
        self.assertEqual({self.during[n]["pid"] for n in A}, {"S00"})
        self.assertEqual({self.during[n]["pid"] for n in self.c.ids if n not in A}, {"S10"})

    def test_minority_knows_it_is_minority_and_majority_does_not(self):
        self.assertTrue(all(self.during[n]["minority"] for n in A))
        self.assertFalse(any(self.during[n]["minority"] for n in self.c.ids if n not in A))

    def test_exclusive_authority_denied_in_minority_only(self):
        self.assertEqual(self.auth_minor, (False, "no_quorum")); self.assertTrue(self.auth_major[0])
        self.assertTrue(self.auth_minor_coord[0]); self.assertTrue(self.auth_local[0])

    def test_each_partition_has_its_own_leader_and_no_cross_claims(self):
        lead_a = {self.during[n]["leader"] for n in A}
        lead_b = {self.during[n]["leader"] for n in self.c.ids if n not in A}
        self.assertEqual((len(lead_a), len(lead_b)), (1, 1))
        self.assertTrue(lead_a <= set(A)); self.assertTrue(lead_b.isdisjoint(set(A)))

    def test_cut_off_nodes_are_unreachable_not_failed(self):
        for n in A:
            self.assertEqual(self.during["S10"]["verdicts"].get(n), "UNREACHABLE")
        for n in self.c.ids:
            if n not in A:
                self.assertEqual(self.during["S00"]["verdicts"].get(n), "UNREACHABLE", n)

    def test_critical_data_buffered_during_partition_with_no_false_delivery(self):
        self.assertFalse(self.delivered_during); self.assertGreaterEqual(self.stored_during, 1)

    def test_buffered_critical_delivered_after_heal_and_expired_deferrable_dropped(self):
        self.assertIn(self.crit, self.c.nodes["S21"].delivered); self.assertNotIn(self.defer, self.c.nodes["S21"].delivered)
        self.assertEqual(len(self.c.nodes["S01"].store), 0); self.assertTrue(self.c.log.of_kind("data.expired_in_store"))

    def test_single_leader_after_rejoin_and_bounded_time(self):
        self.assertIsNotNone(self.rejoin_s); self.assertLessEqual(self.rejoin_s, 40.0)
        self.assertEqual(len(Counter(n.election.leader_at(self.c.clock.now()) for n in self.c.nodes.values())), 1)

    def test_all_nodes_recover_full_quorum_and_one_partition_view(self):
        self.assertFalse(any(n.in_minority for n in self.c.nodes.values()))
        self.assertEqual({n.partition_id for n in self.c.nodes.values()}, {"S00"})

    def test_split_brain_exposure_window_is_bounded(self):
        # A minority-side leader can believe it has quorum only until neighbour timeout + flood delay expire.
        # Exclusive operations inside that window are still protected by fencing tokens.
        window = self.c.nodes["S00"].cfg.neighbor_timeout_s + 3.0
        for r in self.c.log.of_kind("leader.claim"):
            if r["data"]["quorum"] and r["node"] in A and self.cut_t < r["t"] < self.heal_t:
                self.assertLessEqual(r["t"] - self.cut_t, window, r)

    def test_stale_leader_steps_down_after_rejoin(self):
        self.assertGreaterEqual(sum(n.election.stepped_down_count for n in self.c.nodes.values()), 1)

    def test_logs_cover_requirements(self):
        cov = self.c.log.requirements_covered()
        for r in ("ZG-08", "ZG-09", "ZG-10", "ZG-12", "SG-10", "ZG-06"):
            self.assertIn(r, cov)
        self.assertTrue(self.c.log.verify_chain())


class TestRerouteAndLinkLoss(unittest.TestCase):
    def test_single_link_failure_reroutes_within_bound(self):
        c = Constellation(3, 4, seed=2); c.settle(40)
        before = c.nodes["S00"].send_data("S01", {}); c.run(3)
        self.assertEqual(c.nodes["S01"].delivered[before]["hops"], 1)
        c.cut("S00", "S01")
        t = c.run_until(lambda: "S01" not in c.nodes["S00"]._graph(c.clock.now()).get("S00", {}), 20)
        self.assertLessEqual(t, 10.0)
        m = c.nodes["S00"].send_data("S01", {}); c.run(3)
        self.assertIn(m, c.nodes["S01"].delivered); self.assertGreater(c.nodes["S01"].delivered[m]["hops"], 1)

    def test_lossy_links_still_deliver_via_redundant_paths_and_never_duplicate(self):
        c = Constellation(3, 4, seed=5, link_kw={"loss": 0.15}); c.settle(60)
        msgs = {}
        for i in range(40):
            s, d = c.ids[i % 12], c.ids[(i * 5 + 3) % 12]
            if s != d:
                msgs[c.nodes[s].send_data(d, {"i": i})] = (s, d)
            c.run(1)
        c.run(20)
        self.assertGreaterEqual(c.delivery_stats(msgs)["ratio"], 0.7)     # no retransmit layer: loss is visible, not hidden
        self.assertEqual(sum(n.stats["dup"] for n in c.nodes.values()), 0)

    def test_capacity_limit_is_enforced_not_ignored(self):
        c = Constellation(2, 3, seed=6, link_kw={"capacity_Bps": 3000.0}); c.settle(30)
        for _ in range(200):
            c.nodes["S00"].send_data("S02", {"pad": "y" * 200}, priority="DEFERRABLE", ttl=10)
        c.run(5)
        self.assertGreater(c.net.counters["over_capacity"], 0)


class TestStaleNodeRejoin(unittest.TestCase):
    def test_failed_node_returns_cold_and_is_readmitted_with_new_incarnation(self):
        c = Constellation(3, 4, seed=8); c.settle(45)
        c.kill("S11"); c.run(40)
        self.assertEqual(c.nodes["S10"].verdicts.get("S11"), "FAILED")
        c.revive("S11"); c.run(40)
        self.assertEqual(c.nodes["S10"].verdicts.get("S11"), "ALIVE"); self.assertEqual(c.nodes["S11"].incarnation, 1)
        m = c.nodes["S10"].send_data("S11", {}); c.run(4)
        self.assertIn(m, c.nodes["S11"].delivered); self.assertTrue(c.log.of_kind("node.restart"))


class TestLoopFreeDuringReconvergence(unittest.TestCase):
    def test_packet_buffered_at_partition_edge_is_not_lost_to_a_forwarding_loop(self):
        """Regression: a critical packet created just after a cut was routed back and forth (S00->S01->S02 ... ->S03->S00)
        and the replay cache dropped its second pass. Split horizon + bounded revisits fix that."""
        c = Constellation(3, 4, seed=4); c.settle(45)
        cuts = c.partition(A)
        c.run(6)
        mids = {c.nodes["S03"].send_data("S10", {"i": i}, priority="CRITICAL", ttl=900): ("S03", "S10") for i in range(5)}
        c.run(60); c.heal(cuts); c.run(80)
        self.assertEqual(c.delivery_stats(mids)["ratio"], 1.0)


if __name__ == "__main__":
    unittest.main()
