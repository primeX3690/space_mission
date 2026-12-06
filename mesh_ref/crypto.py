"""Crypto-agile message authentication (SG-17, SG-18, ZG-11).

Design rules (docs/quantum_resistant_crypto_policy.md):
  * No bespoke primitives. Only reviewed implementations: ``hashlib``/``hmac`` (SHA-2/SHA-3), ``cryptography``
    (AES-256-GCM, HKDF) and optional ``liboqs`` bindings for NIST FIPS 203/204/205 (ML-KEM, ML-DSA, SLH-DSA).
  * Algorithms are named by profile id + version and checked against a policy that can approve, deprecate or
    forbid them without code changes. Default deny.
  * Symmetric 256-bit profiles authenticate mesh messages: peer/group authentication, NOT non-repudiation.
    Asymmetric PQ profiles are required by policy for ground commands and key establishment; with no backend
    installed the node FAILS CLOSED for those uses.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .messages import Envelope

try:  # optional PQ backend
    import oqs  # type: ignore
    _HAVE_OQS = True
except Exception:  # pragma: no cover
    oqs = None
    _HAVE_OQS = False

OK = "OK"
BAD_TAG = "BAD_TAG"
EXPIRED = "EXPIRED"
REPLAY = "REPLAY"
UNKNOWN_SRC = "UNKNOWN_SRC"
PROFILE_FORBIDDEN = "PROFILE_FORBIDDEN"
PROFILE_UNAVAILABLE = "PROFILE_UNAVAILABLE"
KEY_REVOKED = "KEY_REVOKED"
QUARANTINED = "QUARANTINED"
VERSION_UNSUPPORTED = "VERSION_UNSUPPORTED"


@dataclass(frozen=True)
class Profile:
    pid: str
    kind: str          # MAC | AEAD | KEM | SIG
    standard: str
    needs_backend: Optional[str] = None


PROFILES: Dict[str, Profile] = {
    "SYM-HMAC-SHA3-256-v1": Profile("SYM-HMAC-SHA3-256-v1", "MAC", "FIPS 202 + FIPS 198-1"),
    "SYM-HMAC-SHA2-256-v1": Profile("SYM-HMAC-SHA2-256-v1", "MAC", "FIPS 180-4 + FIPS 198-1"),
    "SYM-AES256GCM-v1": Profile("SYM-AES256GCM-v1", "AEAD", "FIPS 197 + SP 800-38D"),
    "KEM-ML-KEM-768-v1": Profile("KEM-ML-KEM-768-v1", "KEM", "FIPS 203", "oqs"),
    "SIG-ML-DSA-65-v1": Profile("SIG-ML-DSA-65-v1", "SIG", "FIPS 204", "oqs"),
    "SIG-SLH-DSA-SHA2-128s-v1": Profile("SIG-SLH-DSA-SHA2-128s-v1", "SIG", "FIPS 205", "oqs"),
    "LEGACY-HMAC-SHA1-v0": Profile("LEGACY-HMAC-SHA1-v0", "MAC", "none (forbidden)"),   # exists only to test forbidden handling
}

_DIGESTS = {"SYM-HMAC-SHA3-256-v1": hashlib.sha3_256, "SYM-HMAC-SHA2-256-v1": hashlib.sha256}


class CryptoPolicy:
    """Loaded from configs/crypto_policy.yaml (or a dict in tests)."""

    def __init__(self, cfg: dict):
        self.approved: List[str] = list(cfg.get("approved_profiles", []))
        self.deprecated: List[str] = list(cfg.get("deprecated_profiles", []))
        self.forbidden: List[str] = list(cfg.get("forbidden_profiles", []))
        self.mesh_mac_profile: str = cfg.get("mesh_mac_profile", "SYM-HMAC-SHA3-256-v1")
        self.ground_sig_profile: str = cfg.get("ground_command_sig_profile", "SIG-ML-DSA-65-v1")
        self.kem_profile: str = cfg.get("key_establishment_profile", "KEM-ML-KEM-768-v1")
        self.require_pq_for_ground: bool = bool(cfg.get("require_pq_for_ground_commands", True))
        self.replay_window: int = int(cfg.get("replay_window", 64))
        self.auth_fail_threshold: int = int(cfg.get("auth_fail_threshold", 5))
        self.auth_fail_window_s: float = float(cfg.get("auth_fail_window_s", 30.0))
        self.quarantine_s: float = float(cfg.get("quarantine_s", 120.0))
        self.key_rotation_s: float = float(cfg.get("key_rotation_s", 3600.0))
        self.key_grace_s: float = float(cfg.get("key_grace_s", 120.0))
        self.min_protocol_version: int = int(cfg.get("min_protocol_version", 1))

    def classify(self, pid: str) -> str:
        if pid in self.forbidden or pid not in PROFILES:
            return "FORBIDDEN"
        if pid in self.deprecated:
            return "DEPRECATED"
        if pid in self.approved:
            return "APPROVED"
        return "FORBIDDEN"      # default deny

    @staticmethod
    def backend_available(pid: str) -> bool:
        need = PROFILES[pid].needs_backend if pid in PROFILES else None
        return need is None or (need == "oqs" and _HAVE_OQS)


DEFAULT_POLICY = {
    "approved_profiles": ["SYM-HMAC-SHA3-256-v1", "SYM-HMAC-SHA2-256-v1", "SYM-AES256GCM-v1", "KEM-ML-KEM-768-v1",
                          "SIG-ML-DSA-65-v1", "SIG-SLH-DSA-SHA2-128s-v1"],
    "forbidden_profiles": ["LEGACY-HMAC-SHA1-v0"],
}


def hkdf_sha3(secret: bytes, info: bytes, length: int = 32, salt: Optional[bytes] = None) -> bytes:
    return HKDF(algorithm=hashes.SHA3_256(), length=length, salt=salt, info=info).derive(secret)


class KeyStore:
    """Per-node keys derived from a provisioning root: key(node, epoch) = HKDF-SHA3-256(root, "astroevo/mesh/v1|node|epoch").

    Epochs advance every ``key_rotation_s``; the previous epoch is accepted for ``key_grace_s`` after rotation.
    Revocation is per node and final."""

    def __init__(self, root: bytes, policy: CryptoPolicy, t0: float = 0.0):
        if len(root) < 32:
            raise ValueError("provisioning root must be >= 256 bits")
        self._root = root
        self.policy = policy
        self.t0 = t0
        self._revoked: Dict[str, int] = {}

    def epoch_at(self, t: float) -> int:
        return int((t - self.t0) // self.policy.key_rotation_s)

    def key(self, node: str, epoch: int) -> bytes:
        return hkdf_sha3(self._root, f"astroevo/mesh/v1|{node}|{epoch}".encode())

    def pair_key(self, src: str, dst: str, epoch: int) -> bytes:
        """End-to-end payload key for src->dst (AES-256-GCM). Derived from the provisioning root, so it protects against
        outsiders and against forwarders that follow the protocol, NOT against a party that holds the root itself."""
        return hkdf_sha3(self._root, f"astroevo/enc/v1|{src}|{dst}|{epoch}".encode())

    def revoke(self, node: str, upto_epoch: int = 10**9) -> None:
        self._revoked[node] = max(self._revoked.get(node, -1), upto_epoch)

    def is_revoked(self, node: str, epoch: int) -> bool:
        return epoch <= self._revoked.get(node, -1)

    def candidate_epochs(self, t: float) -> List[int]:
        e = self.epoch_at(t)
        c = [e]
        into = (t - self.t0) - e * self.policy.key_rotation_s
        if e > 0 and into <= self.policy.key_grace_s:
            c.append(e - 1)
        return c


class ReplayWindow:
    """Sliding-window anti-replay per sender (RFC 4303 style, window W <= 64 in the Rust mirror)."""

    def __init__(self, width: int = 64):
        self.width = width
        self.highest: Dict[str, int] = {}
        self.bitmap: Dict[str, int] = {}

    def check_and_update(self, src: str, counter: int) -> bool:
        hi = self.highest.get(src, -1)
        if counter > hi:
            shift = counter - hi
            bm = self.bitmap.get(src, 0)
            bm = ((bm << shift) | 1) & ((1 << self.width) - 1) if hi >= 0 else 1
            self.highest[src] = counter
            self.bitmap[src] = bm
            return True
        offset = hi - counter
        if offset >= self.width:
            return False
        bm = self.bitmap.get(src, 0)
        if bm & (1 << offset):
            return False
        self.bitmap[src] = bm | (1 << offset)
        return True

    def reset(self, src: str) -> None:
        self.highest.pop(src, None)
        self.bitmap.pop(src, None)


class MessageAuth:
    """Sign / verify envelopes for ONE node."""

    def __init__(self, node: str, keystore: KeyStore, policy: CryptoPolicy, known_nodes: set):
        self.node = node
        self.ks = keystore
        self.policy = policy
        self.known = set(known_nodes)
        self._counter = 0
        self.replay = ReplayWindow(policy.replay_window)
        self._seen_ids: Dict[str, list] = {}       # msg_id -> [expiry, times_accepted]
        self._fails: Dict[str, List[float]] = {}
        self._quarantine_until: Dict[str, float] = {}
        self.stats: Dict[str, int] = {}

    def next_counter(self) -> int:
        self._counter += 1
        return self._counter

    def sign(self, env: Envelope, now: float) -> Envelope:
        pid = env.profile
        if self.policy.classify(pid) == "FORBIDDEN":
            raise ValueError(f"profile {pid} is forbidden by policy")
        if not CryptoPolicy.backend_available(pid):
            raise RuntimeError(f"profile {pid} backend unavailable")
        if PROFILES[pid].kind != "MAC":
            raise ValueError("mesh envelopes use MAC profiles")
        epoch = self.ks.epoch_at(now)
        env.payload.setdefault("_ep", epoch)
        key = self.ks.key(self.node, epoch)
        env.tag = hmac.new(key, env.signing_bytes(), _DIGESTS[pid]).hexdigest()
        return env

    def verify(self, env: Envelope, now: float, replay_mode: str = "window", allow_revisits: int = 0) -> str:
        """replay_mode: "window" = per-sender counter window (link-local HELLO);
        "id_cache" = msg_id remembered until expiry (routed/flooded/stored traffic, which legitimately arrives late
        and out of order). allow_revisits = extra times the SAME authenticated message may pass this node
        (store-carry-forward and transient loops); copies beyond that are dropped."""
        res = self._verify(env, now, replay_mode, allow_revisits)
        self.stats[res] = self.stats.get(res, 0) + 1
        if res in (BAD_TAG, UNKNOWN_SRC, PROFILE_FORBIDDEN, KEY_REVOKED):
            self._note_failure(env.src, now)
        return res

    def _verify(self, env: Envelope, now: float, replay_mode: str, allow_revisits: int) -> str:
        if self.is_quarantined(env.src, now):
            return QUARANTINED
        if env.version < self.policy.min_protocol_version:
            return VERSION_UNSUPPORTED
        if env.src not in self.known:
            return UNKNOWN_SRC
        if self.policy.classify(env.profile) == "FORBIDDEN":
            return PROFILE_FORBIDDEN
        if not CryptoPolicy.backend_available(env.profile) or PROFILES[env.profile].kind != "MAC":
            return PROFILE_UNAVAILABLE
        if env.expired(now) or env.t_sent > now + 5.0:
            return EXPIRED
        ep = env.payload.get("_ep")
        if not isinstance(ep, int) or ep not in self.ks.candidate_epochs(now):
            return BAD_TAG
        if self.ks.is_revoked(env.src, ep):
            return KEY_REVOKED
        expect = hmac.new(self.ks.key(env.src, ep), env.signing_bytes(), _DIGESTS[env.profile]).hexdigest()
        if not hmac.compare_digest(expect, env.tag):
            return BAD_TAG
        # replay check only AFTER authentication so attackers cannot burn the window
        if replay_mode == "id_cache":
            for k in [k for k, v in self._seen_ids.items() if v[0] < now]:
                del self._seen_ids[k]
            rec = self._seen_ids.get(env.msg_id)
            if rec is not None:
                if rec[1] > allow_revisits:
                    return REPLAY
                rec[1] += 1
                return OK
            self._seen_ids[env.msg_id] = [env.t_sent + env.ttl_s, 1]
            return OK
        if not self.replay.check_and_update(env.src, env.counter):
            return REPLAY
        return OK

    def _note_failure(self, src: str, now: float) -> None:
        w = self.policy.auth_fail_window_s
        lst = [t for t in self._fails.get(src, []) if now - t <= w] + [now]
        self._fails[src] = lst
        if len(lst) >= self.policy.auth_fail_threshold:
            self._quarantine_until[src] = now + self.policy.quarantine_s
            self._fails[src] = []

    def is_quarantined(self, src: str, now: float) -> bool:
        return now < self._quarantine_until.get(src, -1.0)


class PQUnavailable(RuntimeError):
    pass


def pq_backend_available() -> bool:
    return _HAVE_OQS


def kem_roundtrip(policy: CryptoPolicy) -> Tuple[bytes, bytes]:
    """Real ML-KEM encapsulate/decapsulate. Raises PQUnavailable if no backend (fail closed)."""
    if policy.classify(policy.kem_profile) != "APPROVED":
        raise ValueError("KEM profile not approved")
    if not _HAVE_OQS:
        raise PQUnavailable("liboqs-python not installed: pip install liboqs-python")
    with oqs.KeyEncapsulation("ML-KEM-768") as server:      # pragma: no cover
        pub = server.generate_keypair()
        with oqs.KeyEncapsulation("ML-KEM-768") as client:
            ct, ss_c = client.encap_secret(pub)
        return ss_c, server.decap_secret(ct)


def aead_seal(key: bytes, plaintext: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def aead_open(key: bytes, blob: bytes, aad: bytes) -> bytes:
    return AESGCM(key).decrypt(blob[:12], blob[12:], aad)
