"""Authenticated ground-presence beacons via a one-way hash chain (ZG-02, ZG-11).

Problem: ground-loss detection (and therefore autonomy) trusts beacons. If beacons carried only the shared fleet MAC, anyone
holding the fleet root key could forge "ground is here" and suppress autonomous operation.
Solution: ground picks a secret seed, precomputes chain c_k = H^(N-k)(seed) and publishes the ANCHOR c_0 = H^N(seed) inside the
ground-signed autonomy policy bundle. Beacon k discloses c_k. A receiver accepts it only if hashing it forward (k - last) times
reproduces the last accepted element: this needs the seed (preimage resistance of SHA-256), cannot be replayed (index must
advance) and tolerates lost beacons (bounded skip). No secret is held on the satellites.
Capacity is N beacons; ground issues a new signed policy with a new anchor before exhaustion.
"""
from __future__ import annotations

import hashlib
from typing import List, Optional


def _h(b: bytes) -> bytes:
    return hashlib.sha256(b"astroevo/beacon/v1" + b).digest()


class GroundBeaconChain:
    """Ground side: holds the seed, discloses elements in order."""

    def __init__(self, seed: bytes, length: int = 20000):
        if len(seed) != 32 or length < 2:
            raise ValueError("seed must be 32 bytes and length >= 2")
        chain: List[bytes] = [seed]
        for _ in range(length):
            chain.append(_h(chain[-1]))
        self._chain = chain[::-1]            # _chain[0] = anchor = H^N(seed) ... _chain[N] = seed
        self.length = length
        self._next = 1

    @property
    def anchor(self) -> bytes:
        return self._chain[0]

    def next_element(self) -> tuple:
        if self._next > self.length:
            raise RuntimeError("beacon chain exhausted: issue a new signed policy with a new anchor")
        k = self._next
        self._next += 1
        return k, self._chain[k]


class BeaconVerifier:
    """Satellite side: only the public anchor is known."""

    def __init__(self, anchor: bytes, max_skip: int = 1000):
        self.last_index = 0
        self.last_element = anchor
        self.max_skip = max_skip

    def accept(self, index: int, element: bytes) -> bool:
        if not isinstance(index, int) or index <= self.last_index or index - self.last_index > self.max_skip:
            return False
        h = element
        for _ in range(index - self.last_index):
            h = _h(h)
        if h != self.last_element:
            return False
        self.last_index, self.last_element = index, element
        return True
