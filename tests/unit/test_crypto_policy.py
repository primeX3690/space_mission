"""SG-17 / SG-18: authentication, replay, expiry, rotation, revocation, policy agility."""
import unittest
from mesh_ref import crypto
from mesh_ref.crypto import CryptoPolicy, KeyStore, MessageAuth, ReplayWindow, DEFAULT_POLICY
from mesh_ref.messages import Envelope


def mk(policy_over=None):
    cfg = dict(DEFAULT_POLICY); cfg.update(policy_over or {})
    pol = CryptoPolicy(cfg)
    ks = KeyStore(bytes(range(32)), pol)
    known = {"A", "B", "EVIL"}
    return pol, ks, MessageAuth("A", ks, pol, known), MessageAuth("B", ks, pol, known)


def env(counter=1, t=0.0, ttl=60.0, profile="SYM-HMAC-SHA3-256-v1"):
    return Envelope(1, "DATA", "A", "B", f"A:{counter}", counter, t, ttl, "NORMAL", 0, {"v": 1}, profile)


class TestCrypto(unittest.TestCase):
    def test_valid_message_accepted_for_both_mac_profiles(self):
        for prof in ("SYM-HMAC-SHA3-256-v1", "SYM-HMAC-SHA2-256-v1"):
            _, _, a, b = mk()
            self.assertEqual(b.verify(a.sign(env(profile=prof), 1.0), 1.0, "id_cache"), crypto.OK, prof)

    def test_profiles_produce_different_tags(self):
        _, _, a, _ = mk()
        self.assertNotEqual(a.sign(env(profile="SYM-HMAC-SHA3-256-v1"), 1.0).tag, a.sign(env(profile="SYM-HMAC-SHA2-256-v1"), 1.0).tag)

    def test_tampered_payload_rejected(self):
        _, _, a, b = mk()
        e = a.sign(env(), 1.0); e.payload["v"] = 2
        self.assertEqual(b.verify(e, 1.0, "id_cache"), crypto.BAD_TAG)

    def test_hop_count_is_not_authenticated_but_everything_else_is(self):
        _, _, a, b = mk()
        e = a.sign(env(), 1.0); e.hops = 5; e.via = "X"
        self.assertEqual(b.verify(e, 1.0, "id_cache"), crypto.OK)
        e2 = a.sign(env(2), 1.0); e2.dst = "C"
        self.assertEqual(b.verify(e2, 1.0, "id_cache"), crypto.BAD_TAG)

    def test_replay_rejected_id_cache_and_window(self):
        _, _, a, b = mk()
        e = a.sign(env(), 1.0)
        self.assertEqual(b.verify(e, 1.0, "id_cache"), crypto.OK)
        self.assertEqual(b.verify(e, 2.0, "id_cache"), crypto.REPLAY)
        e2 = a.sign(env(7), 1.0)
        self.assertEqual(b.verify(e2, 1.0, "window"), crypto.OK)
        self.assertEqual(b.verify(e2, 1.1, "window"), crypto.REPLAY)

    def test_bounded_revisits_then_drop(self):
        _, _, a, b = mk()
        e = a.sign(env(), 1.0)
        res = [b.verify(e, 1.0 + i * 0.1, "id_cache", allow_revisits=3) for i in range(6)]
        self.assertEqual(res, [crypto.OK] * 4 + [crypto.REPLAY] * 2)

    def test_expired_and_future_dated_rejected(self):
        _, _, a, b = mk()
        self.assertEqual(b.verify(a.sign(env(ttl=5.0), 1.0), 10.0, "id_cache"), crypto.EXPIRED)
        self.assertEqual(b.verify(a.sign(env(2, t=100.0), 100.0), 1.0, "id_cache"), crypto.EXPIRED)

    def test_unknown_sender_and_forged_sender(self):
        _, _, a, b = mk()
        e = a.sign(env(), 1.0); e.src = "MALLORY"
        self.assertEqual(b.verify(e, 1.0, "id_cache"), crypto.UNKNOWN_SRC)
        e2 = a.sign(env(2), 1.0); e2.src = "EVIL"
        self.assertEqual(b.verify(e2, 1.0, "id_cache"), crypto.BAD_TAG)

    def test_failed_auth_quarantines_sender(self):
        _, _, a, b = mk({"auth_fail_threshold": 3, "quarantine_s": 50.0})
        for i in range(3):
            e = a.sign(env(i + 1), 1.0); e.tag = "00" * 32
            b.verify(e, 1.0 + i, "id_cache")
        self.assertEqual(b.verify(a.sign(env(10), 5.0), 5.0, "id_cache"), crypto.QUARANTINED)
        self.assertEqual(b.verify(a.sign(env(11, t=60.0), 60.0), 60.0, "id_cache"), crypto.OK)

    def test_forbidden_profile_rejected_and_cannot_sign(self):
        _, _, a, b = mk()
        with self.assertRaises(ValueError):
            a.sign(env(profile="LEGACY-HMAC-SHA1-v0"), 1.0)
        e = a.sign(env(), 1.0); e.profile = "LEGACY-HMAC-SHA1-v0"
        self.assertEqual(b.verify(e, 1.0, "id_cache"), crypto.PROFILE_FORBIDDEN)

    def test_unlisted_profile_is_default_deny_and_policy_can_deprecate(self):
        pol, *_ = mk()
        self.assertEqual(pol.classify("SOMETHING-HOMEMADE-v9"), "FORBIDDEN")
        pol2, *_ = mk({"deprecated_profiles": ["SYM-HMAC-SHA3-256-v1"]})
        self.assertEqual(pol2.classify("SYM-HMAC-SHA3-256-v1"), "DEPRECATED")

    def test_key_rotation_grace_and_expiry(self):
        pol, ks, a, b = mk({"key_rotation_s": 100.0, "key_grace_s": 10.0})
        e = a.sign(env(t=95.0, ttl=500.0), 95.0)
        self.assertEqual(b.verify(e, 105.0, "id_cache"), crypto.OK)
        e2 = a.sign(env(2, t=95.0, ttl=500.0), 95.0)
        self.assertEqual(b.verify(e2, 150.0, "id_cache"), crypto.BAD_TAG)
        self.assertNotEqual(ks.key("A", 0), ks.key("A", 1)); self.assertNotEqual(ks.key("A", 0), ks.key("B", 0))

    def test_revocation_is_final(self):
        _, ks, a, b = mk()
        ks.revoke("A")
        self.assertEqual(b.verify(a.sign(env(), 1.0), 1.0, "id_cache"), crypto.KEY_REVOKED)

    def test_short_root_key_refused(self):
        with self.assertRaises(ValueError):
            KeyStore(b"short", CryptoPolicy(DEFAULT_POLICY))

    def test_replay_window_semantics(self):
        w = ReplayWindow(8)
        self.assertTrue(w.check_and_update("A", 10)); self.assertTrue(w.check_and_update("A", 8))
        self.assertFalse(w.check_and_update("A", 8)); self.assertFalse(w.check_and_update("A", 1))
        self.assertTrue(w.check_and_update("A", 30)); self.assertFalse(w.check_and_update("A", 10))

    def test_aead_roundtrip_and_tamper(self):
        k = crypto.hkdf_sha3(b"s" * 32, b"ctx")
        blob = crypto.aead_seal(k, b"secret", b"aad")
        self.assertEqual(crypto.aead_open(k, blob, b"aad"), b"secret")
        with self.assertRaises(Exception):
            crypto.aead_open(k, blob, b"other-aad")

    def test_pq_profiles_fail_closed_when_backend_missing(self):
        pol, *_ = mk()
        if crypto.pq_backend_available():
            ss_c, ss_s = crypto.kem_roundtrip(pol)
            self.assertEqual(ss_c, ss_s)
        else:
            with self.assertRaises(crypto.PQUnavailable):
                crypto.kem_roundtrip(pol)
            self.assertFalse(CryptoPolicy.backend_available("SIG-ML-DSA-65-v1"))


if __name__ == "__main__":
    unittest.main()
