"""ZG-05, ZG-06: end-to-end ACK + bounded retransmission closes the 'loss is visible' gap, without claiming a guarantee."""
import unittest
from mesh_ref.node import NodeConfig
from sim_orchestrator.harness import Constellation


def run_traffic(loss, reliable, seed=5, n=40, tail=120, **cfg):
    c = Constellation(3, 4, seed=seed, link_kw={"loss": loss}, node_cfg=NodeConfig(**cfg))
    c.settle(60)
    msgs = {}
    for i in range(n):
        s, d = c.ids[i % 12], c.ids[(i * 5 + 3) % 12]
        if s != d:
            msgs[c.nodes[s].send_data(d, {"i": i}, priority="HIGH", reliable=reliable)] = (s, d)
        c.run(1)
    c.run(tail)
    return c, msgs


class TestReliable(unittest.TestCase):
    def test_reliable_beats_unreliable_under_heavy_loss(self):
        cu, mu = run_traffic(0.20, False)
        cr, mr = run_traffic(0.20, True)
        ru, rr = cu.delivery_stats(mu)["ratio"], cr.delivery_stats(mr)["ratio"]
        self.assertLess(ru, 0.85)                                    # 20% loss per hop really bites without the layer
        self.assertGreaterEqual(rr, 0.97)                            # and ACK+retransmit recovers it
        self.assertGreater(rr - ru, 0.15)

    def test_extreme_loss_is_improved_but_no_guarantee_is_claimed(self):
        """At 30% loss per hop end-to-end retries alone recover most, not all, traffic (a link-layer ARQ is the right
        fix for that regime and is radio-specific). We assert the honest behaviour: better than none, below 100%."""
        cu, mu = run_traffic(0.30, False)
        cr, mr = run_traffic(0.30, True)
        ru, rr = cu.delivery_stats(mu)["ratio"], cr.delivery_stats(mr)["ratio"]
        self.assertGreater(rr, ru + 0.3); self.assertGreaterEqual(rr, 0.85)

    def test_acks_clear_pending_and_retries_are_bounded(self):
        c, m = run_traffic(0.20, True, tail=300)                     # longer than the full retry budget (~210 s backoff)
        self.assertEqual(sum(len(n.pending) for n in c.nodes.values()), 0)       # everything ACKed or given up on
        retx = sum(n.stats["retx"] for n in c.nodes.values())
        self.assertLessEqual(retx, len(m) * 6)                       # never more than the per-message budget
        self.assertGreater(sum(n.stats["acks_rx"] for n in c.nodes.values()), 0)

    def test_no_retransmissions_on_a_healthy_network(self):
        c, m = run_traffic(0.0, True)
        self.assertEqual(sum(n.stats["retx"] for n in c.nodes.values()), 0)
        self.assertEqual(c.delivery_stats(m)["ratio"], 1.0)

    def test_retransmitted_copies_are_never_delivered_twice_to_the_application(self):
        calls = []
        c = Constellation(3, 4, seed=6, link_kw={"loss": 0.3}); c.settle(50)
        for n in c.nodes.values():
            n.on_deliver = lambda env, now, nid=n.id: calls.append((nid, env.payload.get("_rid") or env.msg_id))
        for i in range(25):
            c.nodes["S00"].send_data("S22", {"i": i}, reliable=True); c.run(1)
        c.run(120)
        self.assertEqual(len(calls), len(set(calls)))

    def test_gives_up_after_ttl_when_destination_is_dead_and_says_so(self):
        c = Constellation(3, 4, seed=7); c.settle(45)
        c.kill("S22")
        mid = c.nodes["S00"].send_data("S22", {"x": 1}, reliable=True, ttl=60)
        c.run(100)
        self.assertEqual(len(c.nodes["S00"].pending), 0)
        self.assertEqual(c.nodes["S00"].stats["giveups"], 1)
        self.assertTrue(c.log.of_kind("data.reliable_giveup"))
        self.assertNotIn(mid, c.nodes["S22"].delivered)

    def test_survives_partition_via_store_and_retransmit_without_duplicate_flood(self):
        c = Constellation(3, 4, seed=4); c.settle(45)
        cuts = c.partition(["S00", "S01", "S02", "S03"]); c.run(8)
        mid = c.nodes["S01"].send_data("S21", {"k": 1}, priority="CRITICAL", ttl=900, reliable=True)
        c.run(40); c.heal(cuts); c.run(90)
        self.assertIn(mid, c.nodes["S21"].delivered)
        self.assertEqual(len(c.nodes["S01"].pending), 0)
        self.assertLessEqual(c.nodes["S01"].stats["retx"], 2)        # buffered copy is not duplicated by retries


class TestEncryption(unittest.TestCase):
    def test_roundtrip_and_ciphertext_on_the_wire(self):
        c = Constellation(3, 4, seed=9, node_cfg=NodeConfig(encrypt_payload=True)); c.settle(45)
        wire = []
        orig = c.net.transmit
        def spy(src, nxt, env):
            if env.mtype == "DATA":
                wire.append(env.payload)
            return orig(src, nxt, env)
        c.net.transmit = spy
        secret = {"target": "SECRET-COORDINATES-12.97N-77.59E", "n": 7}
        mid = c.nodes["S00"].send_data("S23", secret); c.run(6)
        self.assertEqual(c.nodes["S23"].delivered[mid]["payload"], secret)
        self.assertTrue(wire and all("_enc" in p for p in wire))
        self.assertFalse(any("SECRET" in str(p) for p in wire))
        self.assertGreaterEqual(c.nodes["S23"].delivered[mid]["hops"], 2)       # it crossed forwarders that could not read it

    def test_tampered_ciphertext_and_wrong_recipient_are_rejected(self):
        c = Constellation(3, 4, seed=10, node_cfg=NodeConfig(encrypt_payload=True)); c.settle(45)
        a = c.nodes["S00"]
        env = a._make("DATA", "S23", {"v": 1}, encrypt=True)
        # wrong recipient: S22 cannot open a message sealed for S23 (AAD and key bind the destination)
        self.assertIsNone(c.nodes["S22"]._decrypt(type(env)(**{**env.__dict__, "dst": "S22"})))
        # tampered ciphertext fails authentication at the destination even if someone re-signed the envelope
        import base64
        blob = bytearray(base64.b64decode(env.payload["_enc"])); blob[-1] ^= 1
        env.payload["_enc"] = base64.b64encode(bytes(blob)).decode()
        self.assertIsNone(c.nodes["S23"]._decrypt(env))

    def test_reliable_and_encrypted_together_under_loss(self):
        c = Constellation(3, 4, seed=11, link_kw={"loss": 0.2}, node_cfg=NodeConfig(encrypt_payload=True)); c.settle(60)
        msgs = {c.nodes["S01"].send_data("S20", {"i": i}, priority="HIGH", reliable=True): i for i in range(20)}
        c.run(150)
        got = [m for m in msgs if m in c.nodes["S20"].delivered]
        self.assertGreaterEqual(len(got), 19)
        for m in got:
            self.assertEqual(c.nodes["S20"].delivered[m]["payload"], {"i": msgs[m]})


if __name__ == "__main__":
    unittest.main()
