"""ZG-07: five simultaneous node failures in a 5x6 constellation (30 nodes)."""
import random
import unittest
from sim_orchestrator.harness import Constellation

DEAD = ["S01", "S12", "S23", "S34", "S40"]


def traffic(c, survivors, n, seed, spacing=1.0, prio="NORMAL"):
    rng = random.Random(seed)
    msgs = {}
    for i in range(n):
        s, d = rng.sample(survivors, 2)
        msgs[c.nodes[s].send_data(d, {"i": i}, priority=prio)] = (s, d)
        c.run(spacing)
    return msgs


class TestFiveFailures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = Constellation(5, 6, seed=3)
        cls.c.settle(45)
        cls.survivors = [n for n in cls.c.ids if n not in DEAD]
        cls.pre = traffic(cls.c, cls.c.ids, 30, seed=1)
        cls.c.run(10)
        cls.c.kill(*DEAD)

        def converged():
            return all(not any(d in nb for nb in cls.c.nodes[s]._graph(cls.c.clock.now()).values() for d in DEAD) for s in cls.survivors)
        cls.recovery_s = cls.c.run_until(converged, 60)
        cls.post = traffic(cls.c, cls.survivors, 80, seed=2)
        cls.c.run(30)

    def test_baseline_delivery_before_failure(self):
        self.assertEqual(self.c.delivery_stats(self.pre)["ratio"], 1.0)

    def test_routing_reconverges_within_bound(self):
        self.assertIsNotNone(self.recovery_s); self.assertLessEqual(self.recovery_s, 12.0)     # neighbour timeout 7 s + triggered-LSA flood

    def test_delivery_ratio_after_failures(self):
        st = self.c.delivery_stats(self.post)
        self.assertGreaterEqual(st["ratio"], 0.99, st)

    def test_survivors_remain_one_connected_component(self):
        comps = self.c.net.components()
        self.assertEqual(len(comps), 1); self.assertEqual(len(comps[0]), 25)

    def test_failures_classified_as_failed_not_merely_unreachable(self):
        for s in self.survivors:
            for d in DEAD:
                self.assertEqual(self.c.nodes[s].verdicts.get(d), "FAILED", (s, d))

    def test_no_false_failure_verdicts_on_live_nodes(self):
        for s in self.survivors:
            for d in self.survivors:
                if s != d:
                    self.assertEqual(self.c.nodes[s].verdicts.get(d, "ALIVE"), "ALIVE")

    def test_no_authentication_rejections_in_healthy_operation(self):
        self.assertEqual(sum(n.stats["rx_rejected"] for n in self.c.nodes.values()), 0)

    def test_event_log_chain_intact_and_covers_requirement(self):
        self.assertTrue(self.c.log.verify_chain()); self.assertIn("ZG-07", self.c.log.requirements_covered())


class TestCutVertexCase(unittest.TestCase):
    """If failures cut the graph, delivery across the cut must NOT be claimed; traffic is buffered and delivered
    after a revived node restores connectivity."""

    def test_cut_vertex_failures_buffer_then_deliver_after_revival(self):
        c = Constellation(2, 6, seed=9); c.settle(45)
        c.kill("S10", "S11", "S12", "S03", "S05"); c.run(30)
        self.assertGreaterEqual(len(c.net.components()), 2)
        m = c.nodes["S01"].send_data("S04", {"p": 1}, priority="HIGH", ttl=900); c.run(30)
        self.assertNotIn(m, c.nodes["S04"].delivered); self.assertEqual(len(c.nodes["S01"].store), 1)
        c.revive("S03", "S10"); c.run(60)
        self.assertIn(m, c.nodes["S04"].delivered); self.assertEqual(len(c.nodes["S01"].store), 0)


if __name__ == "__main__":
    unittest.main()
