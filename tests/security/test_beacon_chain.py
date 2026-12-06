"""ZG-02, ZG-11, SG-17: ground-presence beacons are authenticated by a one-way hash chain, not by the shared fleet key."""
import unittest
from mesh_ref.autonomy import AUTONOMOUS, NOMINAL
from mesh_ref.beacon_chain import BeaconVerifier, GroundBeaconChain
from sim_orchestrator.harness import Constellation

SEED = bytes(range(32))


class TestChain(unittest.TestCase):
    def test_in_order_accepted_replay_and_reorder_rejected(self):
        g = GroundBeaconChain(SEED, 50); v = BeaconVerifier(g.anchor)
        k1, e1 = g.next_element(); k2, e2 = g.next_element(); k3, e3 = g.next_element()
        self.assertTrue(v.accept(k1, e1)); self.assertFalse(v.accept(k1, e1))          # replay
        self.assertTrue(v.accept(k3, e3)); self.assertFalse(v.accept(k2, e2))          # lost beacon tolerated; stale one refused

    def test_forged_elements_rejected_even_with_correct_index(self):
        g = GroundBeaconChain(SEED, 50); v = BeaconVerifier(g.anchor)
        k, e = g.next_element()
        self.assertFalse(v.accept(k, bytes(32))); self.assertFalse(v.accept(k, e[::-1])); self.assertFalse(v.accept(k + 1, e))
        self.assertTrue(v.accept(k, e))

    def test_skip_bound_prevents_cheap_grinding_and_garbage_input_is_safe(self):
        g = GroundBeaconChain(SEED, 3000); v = BeaconVerifier(g.anchor, max_skip=100)
        for _ in range(500): last = g.next_element()
        self.assertFalse(v.accept(*last))                                              # too far ahead for the bound
        for bad in ((None, b""), ("x", b""), (-1, b"\0" * 32), (1, b"")):
            self.assertFalse(v.accept(*bad))

    def test_exhaustion_is_loud(self):
        g = GroundBeaconChain(SEED, 3)
        for _ in range(3): g.next_element()
        with self.assertRaises(RuntimeError): g.next_element()

    def test_anchor_does_not_reveal_future_elements(self):
        g = GroundBeaconChain(SEED, 20)
        self.assertNotIn(g.anchor, [g.next_element()[1] for _ in range(20)][1:])


class TestNodes(unittest.TestCase):
    def test_forged_beacons_cannot_keep_nodes_nominal_after_ground_loss(self):
        c = Constellation(3, 4, seed=41, gateways=["S00"]); c.ground_on = True; c.run(70)
        self.assertTrue(all(n.autonomy.mode == NOMINAL for n in c.nodes.values()))
        c.ground_on = False
        for _ in range(8):                                   # attacker (fleet root key) spams fake beacons for 90 s
            c.ground_command("S00", "ground_beacon", forge="bad_beacon"); c.ground_command("S11", "ground_beacon", forge="bad_beacon"); c.run(11)
        self.assertTrue(all(n.autonomy.mode == AUTONOMOUS for n in c.nodes.values()), {k: v.autonomy.mode for k, v in c.nodes.items()})

    def test_genuine_beacons_still_keep_the_fleet_nominal_and_survive_loss_of_some(self):
        c = Constellation(3, 4, seed=42, gateways=["S00", "S11"], link_kw={"loss": 0.2}); c.ground_on = True; c.run(200)
        self.assertTrue(all(n.autonomy.mode == NOMINAL for n in c.nodes.values()))

    def test_replayed_old_beacon_cannot_resurrect_ground_after_loss(self):
        import copy
        c = Constellation(3, 4, seed=43, gateways=["S00"]); c.ground_on = True
        captured = []
        orig = c.nodes["S00"].receive
        c.nodes["S00"].receive = lambda env, ph: (captured.append(copy.deepcopy(env)), orig(env, ph))[1]
        c.run(60); c.ground_on = False; c.run(90)
        self.assertTrue(all(n.autonomy.mode == AUTONOMOUS for n in c.nodes.values()))
        old = [e for e in captured if e.payload.get("action") == "ground_beacon"][0]
        for n in c.nodes.values():
            n.receive(copy.deepcopy(old), "X")
        c.run(5)
        self.assertTrue(all(n.autonomy.mode == AUTONOMOUS for n in c.nodes.values()))

    def test_node_without_anchor_fails_closed(self):
        c = Constellation(2, 3, seed=44, gateways=["S00"])
        n = c.nodes["S01"]; n.autonomy.policy.beacon_anchor = ""; n.beacon_verifier = None
        c.ground_on = True; c.run(30)
        self.assertTrue(n.ground.lost(c.clock.now()))        # beacons ignored: it behaves as if ground were absent


if __name__ == "__main__":
    unittest.main()
