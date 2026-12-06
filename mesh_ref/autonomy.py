"""Ground-link state and bounded autonomy (ZG-01, ZG-02, ZG-11, ZG-13, ZG-14).

NOMINAL -> AUTONOMOUS -> SAFE ; AUTONOMOUS/SAFE -> HANDOVER -> NOMINAL.
AUTONOMOUS allows only actions in the authenticated policy bundle, within time/action budgets. SAFE allows the
minimum safe set. HANDOVER stages ground commands; each is applied only if fresh, authenticated, newer than the last
applied counter and not in conflict with an active safe operation (no abrupt override)."""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

NOMINAL, AUTONOMOUS, SAFE, HANDOVER = "NOMINAL", "AUTONOMOUS", "SAFE", "HANDOVER"
MIN_SAFE_ACTIONS = {"maintain_attitude", "maintain_power_positive", "emit_beacon", "store_critical_data"}


@dataclass
class AutonomyPolicy:
    policy_id: str
    valid_from: float
    valid_until: float
    allowed_actions: Set[str]
    max_autonomous_s: float
    action_budget: Dict[str, int] = field(default_factory=dict)
    tag: str = ""          # symmetric HMAC seal (simulation convenience; any key holder could re-seal)
    pq_sig: str = ""       # hex asymmetric (hash-based PQ) signature: only the ground private key can produce it
    beacon_anchor: str = ""   # hex anchor of the ground beacon hash chain (covered by the signature when set)

    def body(self) -> bytes:
        d = {"policy_id": self.policy_id, "valid_from": self.valid_from, "valid_until": self.valid_until,
             "allowed_actions": sorted(self.allowed_actions), "max_autonomous_s": self.max_autonomous_s,
             "action_budget": dict(sorted(self.action_budget.items()))}
        if self.beacon_anchor:
            d["beacon_anchor"] = self.beacon_anchor
        return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()

    def seal(self, key: bytes) -> "AutonomyPolicy":
        self.tag = hmac.new(key, self.body(), hashlib.sha3_256).hexdigest()
        return self

    def verify(self, key: bytes) -> bool:
        return hmac.compare_digest(self.tag, hmac.new(key, self.body(), hashlib.sha3_256).hexdigest())

    def seal_pq(self, sign_fn) -> "AutonomyPolicy":
        """sign_fn(bytes) -> signature bytes (e.g. LmsPrivateKey.sign)."""
        self.pq_sig = sign_fn(self.body()).hex()
        return self

    def verify_pq(self, verify_fn) -> bool:
        """verify_fn(message, signature) -> bool (e.g. LmsPublicKey.verify). Never raises."""
        try:
            return bool(self.pq_sig) and verify_fn(self.body(), bytes.fromhex(self.pq_sig))
        except ValueError:
            return False


def next_mode(cur: str, ground_lost: bool, policy_valid: bool, elapsed_s: float, max_autonomous_s: float,
              critical_fault: bool, staged_pending: bool, safe_ops_active: bool) -> str:
    """Pure transition function (mirrored by core_swarm_mesh/src/autonomy.rs and pinned by conformance vectors).
    ``elapsed_s`` = time since the current autonomous episode began; a NEW episode (from NOMINAL/HANDOVER) starts at 0."""
    if critical_fault:
        return SAFE
    if not ground_lost:
        if cur in (AUTONOMOUS, SAFE):
            return HANDOVER
        if cur == HANDOVER and not staged_pending and not safe_ops_active:
            return NOMINAL
        return cur
    m = AUTONOMOUS if cur in (NOMINAL, HANDOVER) else cur
    if cur in (NOMINAL, HANDOVER):
        elapsed_s = 0.0
    if m == AUTONOMOUS and (not policy_valid or elapsed_s > max_autonomous_s):
        m = SAFE
    return m


def command_message(action: str, gcounter: int, t_sent: float, ttl_s: float, conflicts_with) -> bytes:
    """Canonical bytes a ground command signature covers (action, counter, validity window, conflicts)."""
    return json.dumps({"action": action, "gcounter": gcounter, "t_sent": t_sent, "ttl_s": ttl_s,
                       "conflicts_with": sorted(conflicts_with or [])}, sort_keys=True, separators=(",", ":")).encode()


class GroundLink:
    def __init__(self, timeout_s: float = 60.0):
        self.timeout_s = timeout_s
        self.last_contact: Optional[float] = None

    def contact(self, now: float) -> None:
        self.last_contact = now

    def lost(self, now: float) -> bool:
        return self.last_contact is None or now - self.last_contact > self.timeout_s


class AutonomyController:
    def __init__(self, node: str, policy: Optional[AutonomyPolicy], policy_key: bytes, ground: GroundLink, log=None,
                 policy_verify=None):
        self.node = node
        self.ground = ground
        self.log = log
        self.mode = NOMINAL
        self.policy: Optional[AutonomyPolicy] = None
        self._policy_key = policy_key
        self._policy_verify = policy_verify      # if set, ONLY asymmetric (PQ) signatures are accepted: fail closed
        self.episode_start: Optional[float] = None
        self._used: Dict[str, int] = {}
        self.staged: List[dict] = []
        self.applied: List[dict] = []
        self.rejected: List[Tuple[dict, str]] = []
        self.last_applied_counter = -1
        self.active_safe_ops: Set[str] = set()
        self.critical_fault = False
        self.load_policy(policy)

    def load_policy(self, policy: Optional[AutonomyPolicy]) -> bool:
        if policy is None:
            return False
        ok = policy.verify_pq(self._policy_verify) if self._policy_verify is not None else policy.verify(self._policy_key)
        if not ok:
            self._emit("autonomy.policy_rejected", "ZG-13", reason="bad_signature" if self._policy_verify else "bad_tag",
                       policy=policy.policy_id)
            return False
        self.policy = policy
        return True

    def update(self, now: float) -> str:
        prev = self.mode
        policy_ok = self.policy is not None and self.policy.valid_from <= now < self.policy.valid_until
        lost = self.ground.lost(now)
        if lost and prev in (NOMINAL, HANDOVER) and not self.critical_fault:
            self.episode_start = now                    # a new autonomous episode: reset time and action budgets
            self._used = {}
        elapsed = (now - self.episode_start) if self.episode_start is not None else 0.0
        max_s = self.policy.max_autonomous_s if self.policy is not None else 0.0
        self.mode = next_mode(prev, lost, policy_ok, elapsed, max_s, self.critical_fault, bool(self.staged),
                              bool(self.active_safe_ops))
        if self.mode != prev:
            req = "ZG-02" if self.mode == AUTONOMOUS else ("ZG-13" if self.mode == SAFE else "ZG-14")
            self._emit("autonomy.mode", req, frm=prev, to=self.mode, policy=self.policy.policy_id if self.policy else None)
        return self.mode

    def authorize(self, action: str, now: float) -> Tuple[bool, str]:
        self.update(now)
        if self.mode in (NOMINAL, HANDOVER):
            return True, "ground_available"
        if self.mode == SAFE:
            ok = action in MIN_SAFE_ACTIONS
            return ok, "safe_mode_min_set" if ok else "safe_mode_denied"
        pol = self.policy
        if pol is None or action not in pol.allowed_actions:
            self._emit("autonomy.denied", "ZG-13", action=action, reason="not_in_policy")
            return False, "not_in_policy"
        cap = pol.action_budget.get(action)
        if cap is not None and self._used.get(action, 0) >= cap:
            self._emit("autonomy.denied", "ZG-13", action=action, reason="budget_exhausted")
            return False, "budget_exhausted"
        self._used[action] = self._used.get(action, 0) + 1
        self._emit("autonomy.allowed", "ZG-01", action=action, policy=pol.policy_id)
        return True, f"policy:{pol.policy_id}"

    def receive_ground_command(self, cmd: dict, now: float, authentic: bool) -> str:
        if not authentic:
            self.rejected.append((cmd, "unauthenticated"))
            self._emit("ground.cmd_rejected", "ZG-11", reason="unauthenticated", cmd=cmd.get("id"))
            return "unauthenticated"
        if now > cmd["t_sent"] + cmd["ttl_s"]:
            self.rejected.append((cmd, "expired"))
            self._emit("ground.cmd_rejected", "ZG-11", reason="expired", cmd=cmd.get("id"))
            return "expired"
        if cmd["counter"] <= self.last_applied_counter:
            self.rejected.append((cmd, "stale_counter"))
            self._emit("ground.cmd_rejected", "ZG-11", reason="stale_counter", cmd=cmd.get("id"))
            return "stale_counter"
        self.ground.contact(now)
        if cmd.get("action") == "ground_beacon":
            self.update(now)
            return "beacon"
        self.staged.append(cmd)
        self._emit("ground.cmd_staged", "ZG-14", cmd=cmd.get("id"), action=cmd.get("action"))
        self.update(now)
        return "staged"

    def process_staged(self, now: float) -> List[dict]:
        done: List[dict] = []
        for cmd in sorted(self.staged, key=lambda c: c["counter"]):
            if now > cmd["t_sent"] + cmd["ttl_s"]:
                self.staged.remove(cmd)
                self.rejected.append((cmd, "expired_while_staged"))
                continue
            conflict = set(cmd.get("conflicts_with", [])) & self.active_safe_ops
            if conflict:
                self._emit("ground.cmd_deferred", "ZG-14", cmd=cmd.get("id"), conflicts=sorted(conflict))
                continue
            self.staged.remove(cmd)
            self.applied.append(cmd)
            self.last_applied_counter = max(self.last_applied_counter, cmd["counter"])
            self._emit("ground.cmd_applied", "ZG-14", cmd=cmd.get("id"), action=cmd.get("action"))
            done.append(cmd)
        self.update(now)
        return done

    def _emit(self, kind: str, req: str, **kw) -> None:
        if self.log is not None:
            self.log.emit(kind, req, node=self.node, **kw)
