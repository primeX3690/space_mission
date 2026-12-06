"""SG-17, SG-18, ZG-11: hash-based post-quantum signatures (LMS / LM-OTS, SP 800-208 construction)."""
import time
import unittest
from security.pq_signature import LmsExhausted, LmsPrivateKey, LmsPublicKey, N, P

SEED = bytes(range(32))


class TestLms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sk = LmsPrivateKey(SEED, height=3)
        cls.pk = cls.sk.public

    def test_roundtrip_every_leaf_verifies(self):
        sk = LmsPrivateKey(SEED, height=3)
        sigs = [sk.sign(f"msg{i}".encode()) for i in range(8)]
        for i, s in enumerate(sigs):
            self.assertTrue(self.pk.verify(f"msg{i}".encode(), s), i)
        self.assertEqual(sk.remaining, 0)

    def test_wrong_message_wrong_key_and_cross_index_rejected(self):
        sk = LmsPrivateKey(SEED, height=3)
        s0, s1 = sk.sign(b"a"), sk.sign(b"b")
        self.assertFalse(self.pk.verify(b"x", s0))
        other = LmsPrivateKey(bytes(reversed(range(32))), height=3)
        self.assertFalse(other.public.verify(b"a", s0))
        self.assertFalse(self.pk.verify(b"a", s1))

    def test_every_region_of_the_signature_is_authenticated(self):
        sk = LmsPrivateKey(SEED, height=3)
        s = sk.sign(b"command")
        self.assertTrue(self.pk.verify(b"command", s))
        for off in (0, 3, 4, 4 + N - 1, 4 + N, 4 + N + 17 * N, 4 + N + P * N - 1, 4 + N + P * N, len(s) - 1):
            bad = bytearray(s); bad[off] ^= 0x01
            self.assertFalse(self.pk.verify(b"command", bytes(bad)), off)

    def test_malformed_inputs_never_raise_and_never_verify(self):
        s = LmsPrivateKey(SEED, height=3).sign(b"m")
        for bad in (b"", s[:-1], s + b"\0", b"\xff" * len(s), s[:4] + b"\xff" * (len(s) - 4)):
            self.assertFalse(self.pk.verify(b"m", bad))
        wrong_height = LmsPublicKey(self.pk.ident, self.pk.root, 4)
        self.assertFalse(wrong_height.verify(b"m", s))

    def test_state_advances_before_signing_and_exhaustion_is_refused(self):
        seen = []
        sk = LmsPrivateKey(SEED, height=2, persist=seen.append)
        for _ in range(4):
            sk.sign(b"x")
        self.assertEqual(seen, [1, 2, 3, 4])                 # persisted BEFORE each signature was returned
        with self.assertRaises(LmsExhausted):
            sk.sign(b"x")
        self.assertEqual(sk.next_index, 4)                    # failed sign does not move the counter

    def test_resume_from_persisted_state_never_reuses_an_index(self):
        a = LmsPrivateKey(SEED, height=3)
        a.sign(b"1"); a.sign(b"2")
        b = LmsPrivateKey(SEED, height=3, next_q=a.next_index)
        s = b.sign(b"3")
        import struct
        self.assertEqual(struct.unpack(">I", s[:4])[0], 2)
        self.assertTrue(self.pk.verify(b"3", s))

    def test_public_key_is_deterministic_and_serialisable(self):
        self.assertEqual(LmsPrivateKey(SEED, height=3).public.root, self.pk.root)
        pk2 = LmsPublicKey.from_bytes(self.pk.to_bytes())
        s = LmsPrivateKey(SEED, height=3).sign(b"z")
        self.assertTrue(pk2.verify(b"z", s))
        with self.assertRaises(ValueError):
            LmsPublicKey.from_bytes(b"short")

    def test_signature_size_and_verify_cost_are_reasonable_for_onboard_use(self):
        sk = LmsPrivateKey(SEED, height=6)
        s = sk.sign(b"cmd")
        self.assertEqual(len(s), 4 + 32 + 34 * 32 + 6 * 32)    # 1316 bytes at H=6
        t = time.perf_counter()
        for _ in range(20):
            sk.public.verify(b"cmd", s)
        self.assertLess((time.perf_counter() - t) / 20, 0.05)   # Python reference; C implementations are far faster

    def test_bad_parameters_rejected(self):
        with self.assertRaises(ValueError): LmsPrivateKey(b"short")
        with self.assertRaises(ValueError): LmsPrivateKey(SEED, height=0)
        with self.assertRaises(ValueError): LmsPrivateKey(SEED, height=11)

    def test_randomised_signatures_differ_but_both_verify(self):
        sk = LmsPrivateKey(SEED, height=3)
        a, b = sk.sign(b"same"), sk.sign(b"same")
        self.assertNotEqual(a, b); self.assertTrue(self.pk.verify(b"same", a) and self.pk.verify(b"same", b))


if __name__ == "__main__":
    unittest.main()
