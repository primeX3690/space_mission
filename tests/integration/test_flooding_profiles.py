"""SG-20 / ZG-07: control-plane overhead levers (refresh interval, multipoint relays) with their measured trade-offs."""
import unittest
from mesh_ref.node import NodeConfig
from sim_orchestrator.harness import Constellation


def idle_bps(cfg: NodeConfig, planes=5, per=6, seed=3):
    c = Constellation(planes, per, seed=seed, node_cfg=cfg); c.settle(60)
    b0 = c.net.counters["bytes"]; c.run(60)
    return c, (c.net.counters["bytes"] - b0) / 60 / (planes * per)


def reconverge_after_kill(c, dead):
    surv = [x for x in c.ids if x not in dead]
    c.kill(*dead)
    return c.run_until(lambda: all(not any(d in nb for nb in c.nodes[s]._graph(c.clock.now()).values() for d in dead) for s in surv), 60)


class TestFloodingProfiles(unittest.TestCase):
    def test_low_overhead_profile_cuts_idle_bytes_without_slowing_reconvergence(self):
        _, old = idle_bps(NodeConfig(lsa_s=5.0, lsa_max_age_s=16.0))
        c, new = idle_bps(NodeConfig())                                # shipped default: 15 s refresh, 46 s max age
        self.assertLess(new, old / 2.0)
        self.assertLessEqual(reconverge_after_kill(c, ["S01"]), 12.0)   # change is flooded immediately, not on refresh

    def test_lost_triggered_lsa_is_repaired_by_the_periodic_refresh_within_bound(self):
        c = Constellation(3, 4, seed=5, link_kw={"loss": 0.15}); c.settle(120)
        full = sum(len(n.lsdb) for n in c.nodes.values())
        self.assertEqual(full, 12 * 12)                                  # every node knows every other despite loss
        c.kill("S11"); c.run(70)                                          # worst case: one refresh + max-age slack
        self.assertTrue(all("S11" not in nb for n in c.nodes.values() if n.id != "S11" for nb in n._graph(c.clock.now()).values()))

    def test_mpr_selection_covers_every_two_hop_neighbour_and_is_small_in_dense_topologies(self):
        c = Constellation(3, 4, seed=1); n = c.nodes["S00"]
        n.neighbors = {x: {} for x in ["A", "B", "C", "D"]}
        n.two_hop = {"A": {"X", "Y", "Z"}, "B": {"X"}, "C": {"Y"}, "D": {"W"}}       # A alone covers X,Y,Z; D is forced for W
        mprs = n._compute_mprs()
        self.assertEqual(mprs, {"A", "D"})
        covered = set().union(*(n.two_hop[m] for m in mprs)); self.assertEqual(covered, {"X", "Y", "Z", "W"})

    def test_mpr_flooding_still_reaches_everyone_and_survives_failures(self):
        c = Constellation(3, 4, seed=2, node_cfg=NodeConfig(flood_mpr=True)); c.settle(90)
        self.assertEqual(sum(len(n.lsdb) for n in c.nodes.values()), 12 * 12)
        t = reconverge_after_kill(c, ["S12"])
        self.assertIsNotNone(t); self.assertLessEqual(t, 12.0)
        m = c.nodes["S00"].send_data("S23", {}); c.run(5)
        self.assertIn(m, c.nodes["S23"].delivered)


if __name__ == "__main__":
    unittest.main()
