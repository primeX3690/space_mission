"""Authenticated configuration/software update with anti-rollback and automatic rollback (SG-19).

A/B slots. A bundle = (version, epoch, payload) authenticated by a tag. A node (1) verifies the tag (fail closed),
(2) refuses versions <= the highest committed version unless an authenticated rollback authorisation with a higher epoch is
presented, (3) validates the payload via a callback, (4) installs into the INACTIVE slot, switches and starts a trial,
(5) commits only after N consecutive healthy probes, otherwise reverts. Two authentication modes: a symmetric HMAC-SHA3-256 tag
(simulation convenience) or, with ``verify_fn``, an asymmetric hash-based PQ signature (security/pq_signature.py) so the
satellite cannot forge updates. See that module's honest-status note before flight use."""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple


@dataclass
class Bundle:
    version: int
    epoch: int
    payload: Dict[str, Any]
    tag: str = ""
    pq_sig: str = ""      # hex hash-based PQ signature over body(); preferred over the symmetric tag

    def body(self) -> bytes:
        return json.dumps({"version": self.version, "epoch": self.epoch, "payload": self.payload},
                          sort_keys=True, separators=(",", ":")).encode()

    def seal(self, key: bytes) -> "Bundle":
        self.tag = hmac.new(key, self.body(), hashlib.sha3_256).hexdigest()
        return self

    def seal_pq(self, sign_fn) -> "Bundle":
        self.pq_sig = sign_fn(self.body()).hex()
        return self


class UpdateManager:
    def __init__(self, key: bytes, initial: Dict[str, Any], validate: Callable[[Dict[str, Any]], Optional[str]],
                 trial_passes: int = 3, log=None, verify_fn=None):
        """verify_fn(message, signature)->bool: if given, ONLY asymmetric PQ signatures are accepted (the node then holds
        no secret that could forge an update). Without it the symmetric tag is used (simulation convenience)."""
        self._key = key
        self._verify_fn = verify_fn
        self.slots: Dict[str, Optional[Bundle]] = {"A": Bundle(1, 0, initial).seal(key), "B": None}
        self.active = "A"
        self.committed_version = 1
        self.committed_epoch = 0
        self.validate = validate
        self.trial_passes = trial_passes
        self.trial: Optional[Dict[str, Any]] = None
        self.log = log
        self.history: list = []

    @property
    def config(self) -> Dict[str, Any]:
        return self.slots[self.active].payload

    def _emit(self, what: str, **kw) -> None:
        self.history.append((what, kw))
        if self.log is not None:
            self.log.emit(f"update.{what}", "SG-19", **kw)

    def offer(self, b: Bundle) -> Tuple[bool, str]:
        try:
            if self._verify_fn is not None:
                ok = bool(b.pq_sig) and self._verify_fn(b.body(), bytes.fromhex(b.pq_sig))
            else:
                ok = hmac.compare_digest(b.tag, hmac.new(self._key, b.body(), hashlib.sha3_256).hexdigest())
        except Exception:
            ok = False
        if not ok:
            reason = "bad_signature" if self._verify_fn is not None else "bad_tag"
            self._emit("rejected", reason=reason, version=b.version)
            return False, reason
        if self.trial is not None:
            self._emit("rejected", reason="trial_in_progress", version=b.version)
            return False, "trial_in_progress"
        rollback_auth = b.epoch > self.committed_epoch
        if b.version <= self.committed_version and not rollback_auth:
            self._emit("rejected", reason="rollback_or_replay", version=b.version)
            return False, "rollback_or_replay"
        err = self.validate(b.payload)
        if err:
            self._emit("rejected", reason=f"invalid:{err}", version=b.version)
            return False, f"invalid:{err}"
        inactive = "B" if self.active == "A" else "A"
        self.slots[inactive] = b
        self.trial = {"prev": self.active, "slot": inactive, "passes": 0}
        self.active = inactive
        self._emit("trial_started", version=b.version, slot=inactive)
        return True, "trial_started"

    def health(self, healthy: bool) -> str:
        if self.trial is None:
            return "no_trial"
        if not healthy:
            self.active = self.trial["prev"]
            v = self.slots[self.trial["slot"]].version
            self.trial = None
            self._emit("rolled_back", failed_version=v, active_slot=self.active)
            return "rolled_back"
        self.trial["passes"] += 1
        if self.trial["passes"] >= self.trial_passes:
            b = self.slots[self.active]
            self.committed_version, self.committed_epoch = max(b.version, self.committed_version), max(b.epoch, self.committed_epoch)
            self.trial = None
            self._emit("committed", version=b.version)
            return "committed"
        return "trial"
