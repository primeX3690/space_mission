"""ZG-06 / ZG-15: queue limits, priority, expiry, no starvation of CRITICAL."""
import unittest
from mesh_ref.messages import Envelope
from mesh_ref.store_forward import StoreCarryForward


def env(i, prio="NORMAL", t=0.0, ttl=100.0, pad=0):
    return Envelope(1, "DATA", "A", "B", f"m{i}", i, t, ttl, prio, 0, {"pad": "x" * pad})


class TestStore(unittest.TestCase):
    def test_expiry_removes_and_counts(self):
        s = StoreCarryForward()
        self.assertTrue(s.enqueue(env(1, ttl=10), 0))
        self.assertEqual(len(s.purge_expired(11)), 1)
        self.assertEqual(s.stats.expired, 1)
        self.assertFalse(s.enqueue(env(2, ttl=1), 5))

    def test_priority_order_on_drain(self):
        s = StoreCarryForward()
        for i, p in enumerate(["DEFERRABLE", "NORMAL", "CRITICAL", "HIGH"]):
            s.enqueue(env(i, p, t=float(i)), 0)
        self.assertEqual([e.priority for e in s.drain(1, lambda e: True)], ["CRITICAL", "HIGH", "NORMAL", "DEFERRABLE"])

    def test_full_queue_evicts_lowest_priority_first(self):
        s = StoreCarryForward(max_packets=3)
        s.enqueue(env(1, "DEFERRABLE"), 0); s.enqueue(env(2, "NORMAL"), 0); s.enqueue(env(3, "HIGH"), 0)
        self.assertTrue(s.enqueue(env(4, "CRITICAL"), 0))
        ids = {e.msg_id for e in s._q}
        self.assertNotIn("m1", ids); self.assertIn("m4", ids)

    def test_low_priority_cannot_evict_higher(self):
        s = StoreCarryForward(max_packets=2)
        s.enqueue(env(1, "CRITICAL"), 0); s.enqueue(env(2, "HIGH"), 0)
        self.assertFalse(s.enqueue(env(3, "DEFERRABLE"), 0))
        self.assertEqual(s.stats.rejected_full, 1)
        self.assertEqual({e.msg_id for e in s._q}, {"m1", "m2"})

    def test_reserved_capacity_protects_critical(self):
        one = env(0, "NORMAL", pad=100).size_bytes()
        s = StoreCarryForward(max_bytes=one * 10)
        for i in range(30):
            s.enqueue(env(i, "DEFERRABLE", pad=100), 0)
        self.assertLessEqual(len(s), 6)                    # 40% reserved for CRITICAL+HIGH
        self.assertGreater(s.stats.evicted, 0)
        self.assertTrue(s.enqueue(env(100, "CRITICAL", pad=100), 0))

    def test_duplicates_idempotent(self):
        s = StoreCarryForward()
        s.enqueue(env(1), 0); s.enqueue(env(1), 0)
        self.assertEqual(len(s), 1)

    def test_bytes_never_exceed_limit(self):
        s = StoreCarryForward(max_bytes=5000)
        for i in range(200):
            s.enqueue(env(i, ["CRITICAL", "HIGH", "NORMAL", "DEFERRABLE"][i % 4], pad=60), 0)
            self.assertLessEqual(s.bytes_used(), 5000)


if __name__ == "__main__":
    unittest.main()
