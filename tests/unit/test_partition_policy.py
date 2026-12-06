"""ZG-08 / ZG-09 decision authority table, quorum arithmetic and lease ordering."""
import unittest
from mesh_ref.leader import has_quorum, Lease, LeaseElection
from mesh_ref.partition_policy import authority, LOCAL, COORDINATED, EXCLUSIVE


class TestPartitionPolicy(unittest.TestCase):
    def test_local_never_needs_anything(self):
        self.assertTrue(authority(LOCAL, 0, False, None)[0])

    def test_coordinated_needs_leader_only(self):
        self.assertFalse(authority(COORDINATED, 0, False, None)[0]); self.assertTrue(authority(COORDINATED, 0, False, "S1")[0])

    def test_exclusive_needs_quorum_and_leader(self):
        self.assertEqual(authority(EXCLUSIVE, 0, False, "S1"), (False, "no_quorum"))
        self.assertEqual(authority(EXCLUSIVE, 0, True, None), (False, "no_leader"))
        self.assertTrue(authority(EXCLUSIVE, 0, True, "S1")[0])

    def test_quorum_is_strict_majority(self):
        self.assertTrue(has_quorum(7, 12)); self.assertFalse(has_quorum(6, 12)); self.assertTrue(has_quorum(1, 1)); self.assertFalse(has_quorum(0, 0))

    def test_two_halves_cannot_both_have_quorum(self):
        for total in range(1, 40):
            for a in range(0, total + 1):
                self.assertFalse(has_quorum(a, total) and has_quorum(total - a, total))


class TestLease(unittest.TestCase):
    def test_stale_lease_ignored(self):
        e = LeaseElection("B")
        self.assertFalse(e.on_lease(Lease(1, "A", 5.0), 10.0)); self.assertIsNone(e.leader_at(10.0))

    def test_higher_term_wins_and_same_term_lowest_id_wins(self):
        e = LeaseElection("Z")
        e.on_lease(Lease(1, "M", 100), 0); e.on_lease(Lease(1, "C", 100), 0)
        self.assertEqual(e.leader_at(1), "C")
        e.on_lease(Lease(1, "X", 100), 0); self.assertEqual(e.leader_at(1), "C")
        e.on_lease(Lease(2, "X", 100), 0); self.assertEqual(e.leader_at(1), "X")

    def test_prefix_ids_ordered_by_plain_string_order(self):
        self.assertGreater(Lease(1, "S1", 9).key(), Lease(1, "S10", 9).key())       # "S1" < "S10" -> S1 wins

    def test_lease_expires_without_renewal_then_reelection_with_rank_backoff(self):
        a, b = LeaseElection("A", startup_hold_s=0), LeaseElection("B", startup_hold_s=0)
        comp = {"A", "B"}
        l = a.maybe_claim(0.0, comp, comp)
        self.assertIsNotNone(l); b.on_lease(l, 0.0)
        self.assertEqual(b.leader_at(1.0), "A")
        self.assertIsNone(b.leader_at(l.expiry + 0.1))
        self.assertIsNone(b.maybe_claim(l.expiry + 0.1, comp, comp))                # rank 1 waits its backoff
        l2 = b.maybe_claim(l.expiry + 0.1 + 1.6, {"B"}, {"B"})
        self.assertIsNotNone(l2); self.assertGreater(l2.term, l.term)

    def test_old_leader_steps_down_on_higher_term(self):
        a = LeaseElection("A", startup_hold_s=0)
        l = a.maybe_claim(0.0, {"A"}, {"A"})
        self.assertTrue(a.am_leader(0.1))
        a.on_lease(Lease(l.term + 1, "B", 50), 1.0)
        self.assertFalse(a.am_leader(1.0)); self.assertEqual(a.stepped_down_count, 1)

    def test_ineligible_leader_relinquishes(self):
        a = LeaseElection("A", startup_hold_s=0)
        a.maybe_claim(0.0, {"A"}, {"A"})
        self.assertIsNone(a.maybe_claim(5.0, {"A"}, set())); self.assertFalse(a.am_leader(5.0))


if __name__ == "__main__":
    unittest.main()
