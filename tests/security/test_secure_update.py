"""SG-19: authenticated update, anti-rollback, trial and automatic rollback."""
import unittest
from mesh_ref.clock import SimClock
from mesh_ref.eventlog import EventLog
from security.key_lifecycle import fingerprint, rotation_schedule
from security.secure_update import Bundle, UpdateManager

KEY = bytes(range(32))


def validate(cfg):
    if cfg.get("hello_s", 0) <= 0:
        return "hello_s_must_be_positive"
    if cfg.get("hello_s", 0) * 2 > cfg.get("neighbor_timeout_s", 0):
        return "timeout_too_small"
    return None


def mgr(log=None):
    return UpdateManager(KEY, {"hello_s": 2.0, "neighbor_timeout_s": 7.0}, validate, trial_passes=3, log=log)


class TestUpdate(unittest.TestCase):
    def test_valid_update_trial_then_commit(self):
        m = mgr()
        ok, _ = m.offer(Bundle(2, 0, {"hello_s": 1.0, "neighbor_timeout_s": 5.0}).seal(KEY))
        self.assertTrue(ok); self.assertEqual(m.config["hello_s"], 1.0)
        self.assertEqual([m.health(True) for _ in range(3)], ["trial", "trial", "committed"]); self.assertEqual(m.committed_version, 2)

    def test_unauthenticated_and_tampered_rejected(self):
        m = mgr()
        self.assertEqual(m.offer(Bundle(2, 0, {"hello_s": 1.0, "neighbor_timeout_s": 5.0}).seal(b"\x09" * 32)), (False, "bad_tag"))
        b2 = Bundle(2, 0, {"hello_s": 1.0, "neighbor_timeout_s": 5.0}).seal(KEY); b2.payload["hello_s"] = 0.1
        self.assertEqual(m.offer(b2), (False, "bad_tag")); self.assertEqual(m.config["hello_s"], 2.0)

    def test_anti_rollback_and_replay(self):
        m = mgr()
        m.offer(Bundle(5, 0, {"hello_s": 1.0, "neighbor_timeout_s": 5.0}).seal(KEY))
        for _ in range(3): m.health(True)
        self.assertEqual(m.offer(Bundle(4, 0, {"hello_s": 3.0, "neighbor_timeout_s": 9.0}).seal(KEY)), (False, "rollback_or_replay"))
        self.assertEqual(m.offer(Bundle(5, 0, {"hello_s": 3.0, "neighbor_timeout_s": 9.0}).seal(KEY)), (False, "rollback_or_replay"))
        self.assertTrue(m.offer(Bundle(4, 1, {"hello_s": 3.0, "neighbor_timeout_s": 9.0}).seal(KEY))[0])     # higher epoch = authorised rollback

    def test_invalid_payload_rejected_before_install(self):
        m = mgr()
        self.assertEqual(m.offer(Bundle(2, 0, {"hello_s": 5.0, "neighbor_timeout_s": 6.0}).seal(KEY))[1], "invalid:timeout_too_small")
        self.assertEqual(m.active, "A")

    def test_failed_health_rolls_back_automatically(self):
        m = mgr()
        m.offer(Bundle(2, 0, {"hello_s": 1.0, "neighbor_timeout_s": 5.0}).seal(KEY)); m.health(True)
        self.assertEqual(m.health(False), "rolled_back"); self.assertEqual(m.config["hello_s"], 2.0); self.assertEqual(m.committed_version, 1)

    def test_no_second_update_during_trial_and_events_logged(self):
        clk = SimClock(0); log = EventLog(clk); m = mgr(log)
        m.offer(Bundle(2, 0, {"hello_s": 1.0, "neighbor_timeout_s": 5.0}).seal(KEY))
        self.assertEqual(m.offer(Bundle(3, 0, {"hello_s": 1.5, "neighbor_timeout_s": 6.0}).seal(KEY)), (False, "trial_in_progress"))
        self.assertIn("SG-19", log.requirements_covered()); self.assertTrue(log.verify_chain())

    def test_key_fingerprint_stable_and_schedule(self):
        self.assertEqual(fingerprint(KEY), fingerprint(KEY)); self.assertNotEqual(fingerprint(KEY), fingerprint(b"x" * 32))
        from mesh_ref.crypto import CryptoPolicy, DEFAULT_POLICY, KeyStore
        ks = KeyStore(KEY, CryptoPolicy({**DEFAULT_POLICY, "key_rotation_s": 100.0}))
        self.assertEqual(rotation_schedule(ks, 50, 350), [100.0, 200.0, 300.0])


class TestPqSignedUpdates(unittest.TestCase):
    def setUp(self):
        from security.pq_signature import LmsPrivateKey
        self.signer = LmsPrivateKey(b"\x21" * 32, height=4)
        self.m = UpdateManager(KEY, {"hello_s": 2.0, "neighbor_timeout_s": 7.0}, validate, verify_fn=self.signer.public.verify)

    def test_genuine_pq_signed_update_accepted_and_symmetric_key_holder_cannot_forge(self):
        good = Bundle(2, 0, {"hello_s": 1.0, "neighbor_timeout_s": 5.0}).seal_pq(self.signer.sign)
        self.assertTrue(self.m.offer(good)[0])
        m2 = UpdateManager(KEY, {"hello_s": 2.0, "neighbor_timeout_s": 7.0}, validate, verify_fn=self.signer.public.verify)
        forged = Bundle(2, 0, {"hello_s": 0.5, "neighbor_timeout_s": 5.0}).seal(KEY)           # holds the symmetric key, not the signing key
        self.assertEqual(m2.offer(forged), (False, "bad_signature"))

    def test_tampered_pq_signed_update_rejected_and_rollback_rules_still_apply(self):
        b = Bundle(2, 0, {"hello_s": 1.0, "neighbor_timeout_s": 5.0}).seal_pq(self.signer.sign); b.payload["hello_s"] = 0.9
        self.assertEqual(self.m.offer(b), (False, "bad_signature"))
        ok = Bundle(5, 0, {"hello_s": 1.0, "neighbor_timeout_s": 5.0}).seal_pq(self.signer.sign)
        self.m.offer(ok)
        for _ in range(3): self.m.health(True)
        old = Bundle(4, 0, {"hello_s": 3.0, "neighbor_timeout_s": 9.0}).seal_pq(self.signer.sign)
        self.assertEqual(self.m.offer(old), (False, "rollback_or_replay"))


if __name__ == "__main__":
    unittest.main()
