"""Stateful hash-based signatures: LMS with LM-OTS (NIST SP 800-208 / RFC 8554 construction), SHA-256, w=8.

Why this scheme: it is a NIST-approved, post-quantum signature whose security rests only on SHA-256 (no lattice or
number-theory assumptions), and verification needs only the PUBLIC key. A satellite holding the public key can verify
ground commands, policy bundles and updates but can never forge them, even if every satellite key is compromised.

Construction (follows RFC 8554 section 4-5 hash inputs and domain separators):
  * LM-OTS (n=32, w=8, p=34, ls=0): x[i]=H(I||q||i||0xff||SEED); chains of 255 hashes; public K=H(I||q||D_PBLC||y[0..p-1]).
    Signature = (C, y[i] = chain(x[i], a_i)) where a = Q||Cksm(Q), Q=H(I||q||D_MESG||C||message).
  * LMS tree of height H: leaf T[2^H+q]=H(I||(2^H+q)||D_LEAF||K_q), node T[r]=H(I||r||D_INTR||T[2r]||T[2r+1]).
  * Signature = (q, C, y[0..33], authentication path[0..H-1]); public key = (I, T[1], H).

HONEST STATUS: a from-scratch implementation of a standardised scheme. It is validated here by property tests (all leaves
verify, every byte of the signature is bound, wrong key/message rejected, state reuse refused) but NOT against the RFC 8554
known-answer vectors, and the serialisation is a simple fixed layout, not byte-identical to RFC 8554. For flight use, replace
it with a reviewed implementation (e.g. liboqs / a validated HSM) behind the same sign()/verify() seam.

STATEFUL: a one-time key MUST NEVER sign twice. ``LmsPrivateKey.sign`` advances the counter BEFORE returning (write-ahead via
``persist``), refuses when exhausted, and cannot be rewound. Back-ups of the private state are dangerous for the same reason.
"""
from __future__ import annotations

import functools
import hashlib
import os
import secrets
import struct
from typing import Callable, List, Optional, Tuple

N = 32            # hash output bytes (SHA-256)
W = 8             # Winternitz parameter (bits)
P = 34            # number of chains for n=32, w=8: 32 message bytes + 2 checksum bytes
D_PBLC, D_MESG, D_LEAF, D_INTR = 0x8080, 0x8181, 0x8282, 0x8383


def _h(*parts: bytes) -> bytes:
    h = hashlib.sha256()
    for p in parts:
        h.update(p)
    return h.digest()


def _u32(x: int) -> bytes:
    return struct.pack(">I", x)


def _u16(x: int) -> bytes:
    return struct.pack(">H", x)


def _cksm(q_digest: bytes) -> int:
    return sum(255 - b for b in q_digest) & 0xFFFF


def _digits(q_digest: bytes) -> bytes:
    return q_digest + _u16(_cksm(q_digest))


def _x(seed: bytes, ident: bytes, q: int, i: int) -> bytes:
    return _h(ident, _u32(q), _u16(i), b"\xff", seed)


def _chain(ident: bytes, q: int, i: int, start: bytes, a: int, b: int) -> bytes:
    tmp = start
    for j in range(a, b):
        tmp = _h(ident, _u32(q), _u16(i), bytes([j]), tmp)
    return tmp


def _ots_public(seed: bytes, ident: bytes, q: int) -> bytes:
    ys = [_chain(ident, q, i, _x(seed, ident, q, i), 0, 255) for i in range(P)]
    return _h(ident, _u32(q), _u16(D_PBLC), *ys)


class LmsPublicKey:
    def __init__(self, ident: bytes, root: bytes, height: int):
        self.ident, self.root, self.height = ident, root, height

    @property
    def sig_len(self) -> int:
        return 4 + N + P * N + self.height * N

    def to_bytes(self) -> bytes:
        return bytes([self.height]) + self.ident + self.root

    @classmethod
    def from_bytes(cls, b: bytes) -> "LmsPublicKey":
        if len(b) != 1 + 16 + N:
            raise ValueError("bad public key length")
        return cls(b[1:17], b[17:], b[0])

    def verify(self, message: bytes, sig: bytes) -> bool:
        """True only for a structurally valid signature that reconstructs the root. Never raises on bad input."""
        try:
            if len(sig) != self.sig_len:
                return False
            q = struct.unpack(">I", sig[:4])[0]
            if q >= (1 << self.height):
                return False
            c = sig[4:4 + N]
            ys = [sig[4 + N + i * N: 4 + N + (i + 1) * N] for i in range(P)]
            path = [sig[4 + N + P * N + i * N: 4 + N + P * N + (i + 1) * N] for i in range(self.height)]
            a = _digits(_h(self.ident, _u32(q), _u16(D_MESG), c, message))
            zs = [_chain(self.ident, q, i, ys[i], a[i], 255) for i in range(P)]
            kc = _h(self.ident, _u32(q), _u16(D_PBLC), *zs)
            node = (1 << self.height) + q
            tmp = _h(self.ident, _u32(node), _u16(D_LEAF), kc)
            for sib in path:
                if node & 1:
                    tmp = _h(self.ident, _u32(node >> 1), _u16(D_INTR), sib, tmp)
                else:
                    tmp = _h(self.ident, _u32(node >> 1), _u16(D_INTR), tmp, sib)
                node >>= 1
            return tmp == self.root
        except Exception:
            return False


@functools.lru_cache(maxsize=16)
def _build_tree(seed: bytes, ident: bytes, height: int) -> Tuple[Tuple[bytes, ...], bytes]:
    """Return (tree nodes indexed 1..2^(H+1)-1 as a tuple with index 0 unused, root). Cached: pure function of inputs."""
    leaves = 1 << height
    t: List[bytes] = [b""] * (2 * leaves)
    for q in range(leaves):
        t[leaves + q] = _h(ident, _u32(leaves + q), _u16(D_LEAF), _ots_public(seed, ident, q))
    for r in range(leaves - 1, 0, -1):
        t[r] = _h(ident, _u32(r), _u16(D_INTR), t[2 * r], t[2 * r + 1])
    return tuple(t), t[1]


class LmsExhausted(RuntimeError):
    pass


class LmsPrivateKey:
    def __init__(self, seed: bytes, height: int = 6, ident: Optional[bytes] = None, next_q: int = 0,
                 persist: Optional[Callable[[int], None]] = None):
        if len(seed) != N:
            raise ValueError("seed must be 32 bytes")
        if not 1 <= height <= 10:
            raise ValueError("height must be 1..10 (keygen cost grows as 2^H)")
        self._seed = seed
        self.height = height
        self.ident = ident if ident is not None else _h(b"astroevo/lms/I", seed)[:16]
        self._q = next_q
        self._persist = persist
        self._tree, root = _build_tree(seed, self.ident, height)
        self.public = LmsPublicKey(self.ident, root, height)

    @classmethod
    def generate(cls, height: int = 6, persist=None) -> "LmsPrivateKey":
        return cls(secrets.token_bytes(N), height, persist=persist)

    @property
    def next_index(self) -> int:
        return self._q

    @property
    def remaining(self) -> int:
        return (1 << self.height) - self._q

    def sign(self, message: bytes) -> bytes:
        if self._q >= (1 << self.height):
            raise LmsExhausted("one-time keys exhausted: rotate to a new key pair")
        q = self._q
        self._q += 1                              # advance BEFORE producing the signature (never reuse an index)
        if self._persist is not None:
            self._persist(self._q)                # write-ahead: durable before the signature leaves this function
        c = os.urandom(N)
        a = _digits(_h(self.ident, _u32(q), _u16(D_MESG), c, message))
        ys = [_chain(self.ident, q, i, _x(self._seed, self.ident, q, i), 0, a[i]) for i in range(P)]
        node = (1 << self.height) + q
        path = []
        for _ in range(self.height):
            path.append(self._tree[node ^ 1])
            node >>= 1
        return _u32(q) + c + b"".join(ys) + b"".join(path)
