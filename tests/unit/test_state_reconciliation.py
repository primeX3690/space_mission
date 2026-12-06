"""ZG-10: merge is deterministic, commutative, associative, idempotent."""
import itertools
import unittest
from mesh_ref.messages import Envelope
from mesh_ref.reconcile import Versioned, Fenced, HybridClock, merge_lww, merge_fenced, merge_msgset, merge_events


def V(v, w, c, n): return Versioned(v, (w, c, n))


class TestReconcile(unittest.TestCase):
    def test_lww_highest_hlc_wins_and_logs_conflict(self):
        m, conf = merge_lww({"mode": V("A", 5.0, 0, "n1")}, {"mode": V("B", 6.0, 0, "n2")})
        self.assertEqual(m["mode"].value, "B"); self.assertEqual(len(conf), 1)

    def test_tie_on_wall_clock_broken_by_node_id(self):
        a = {"k": V("x", 5.0, 0, "n1")}; b = {"k": V("y", 5.0, 0, "n2")}
        self.assertEqual(merge_lww(a, b)[0]["k"].value, "y"); self.assertEqual(merge_lww(b, a)[0]["k"].value, "y")

    def test_commutative_associative_idempotent(self):
        s1 = {"a": V(1, 1, 0, "n1"), "b": V(2, 5, 0, "n1")}
        s2 = {"a": V(3, 2, 0, "n2"), "c": V(4, 1, 0, "n2")}
        s3 = {"b": V(5, 6, 1, "n3"), "c": V(6, 9, 0, "n3")}
        base = merge_lww(merge_lww(s1, s2)[0], s3)[0]
        for p in itertools.permutations([s1, s2, s3]):
            self.assertEqual(merge_lww(merge_lww(p[0], p[1])[0], p[2])[0], base)
        self.assertEqual(merge_lww(base, base)[0], base)

    def test_fencing_token_beats_later_wall_clock(self):
        old = {"payload1": Fenced("S1", 3, (999.0, 0, "S1"))}; new = {"payload1": Fenced("S2", 4, (10.0, 0, "S2"))}
        m, conf = merge_fenced(old, new)
        self.assertEqual(m["payload1"].owner, "S2"); self.assertEqual(conf[0]["loser"], "S1")
        self.assertEqual(merge_fenced(new, old)[0], m)

    def test_msgset_dedup_and_stale_drop(self):
        e = lambda i, ttl: Envelope(1, "DATA", "A", "B", f"m{i}", i, 0.0, ttl, "NORMAL", 0, {})
        out, dups, stale = merge_msgset({"m1": e(1, 100), "m2": e(2, 5)}, {"m1": e(1, 100), "m3": e(3, 100)}, now=50.0)
        self.assertEqual(sorted(out), ["m1", "m3"]); self.assertEqual((dups, stale), (1, 1))

    def test_event_merge_is_union_and_ordered(self):
        a = [{"node": "n1", "seq": 0, "t": 1.0}, {"node": "n1", "seq": 1, "t": 3.0}]
        b = [{"node": "n2", "seq": 0, "t": 2.0}, {"node": "n1", "seq": 1, "t": 3.0}]
        m = merge_events(a, b)
        self.assertEqual([(r["node"], r["seq"]) for r in m], [("n1", 0), ("n2", 0), ("n1", 1)])
        self.assertEqual(merge_events(b, a), m)

    def test_hybrid_clock_monotonic_even_if_wall_goes_back(self):
        h = HybridClock("n1")
        s1 = h.stamp(10.0); s2 = h.stamp(9.0); s3 = h.stamp(9.0)
        self.assertTrue(s1 < s2 < s3)


if __name__ == "__main__":
    unittest.main()
