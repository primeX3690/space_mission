"""Key lifecycle helpers over mesh_ref.crypto.KeyStore (SG-17): fingerprints and rotation schedule."""
from __future__ import annotations

import hashlib
from typing import List

from mesh_ref.crypto import KeyStore


def fingerprint(key: bytes) -> str:
    return hashlib.sha3_256(b"astroevo/fp/v1|" + key).hexdigest()[:16]


def rotation_schedule(ks: KeyStore, t0: float, t1: float) -> List[float]:
    step = ks.policy.key_rotation_s
    out, t = [], ks.t0 + (int((t0 - ks.t0) // step) + 1) * step
    while t <= t1:
        out.append(t)
        t += step
    return out
