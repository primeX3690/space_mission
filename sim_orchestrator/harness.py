"""Constellation builder + deterministic stepping loop used by scenarios and tests."""
from __future__ import annotations

import random
from typing import Dict, Iterable, List, Optional, Tuple

from mesh_ref.autonomy import AutonomyPolicy, command_message
from mesh_ref.clock import SimClock
from mesh_ref.crypto import CryptoPolicy, DEFAULT_POLICY, KeyStore, MessageAuth
from mesh_ref.eventlog import EventLog
from mesh_ref.netsim import SimNetwork, lk
from mesh_ref.node import Node, NodeConfig
from mesh_ref.beacon_chain import GroundBeaconChain
from security.pq_signature import LmsPrivateKey

POLICY_KEY = bytes(range(32))


def _policy(valid_until: float, max_s: float) -> AutonomyPolicy:
    return AutonomyPolicy("AP-001", 0.0, valid_until,
                          {"maintain_attitude", "maintain_power_positive", "emit_beacon", "store_critical_data",
                           "reroute_traffic", "run_payload_task", "shed_deferrable"},
                          max_s, {"run_payload_task": 1000})


def default_autonomy_policy(valid_until: float = 1e9, max_s: float = 3600.0) -> AutonomyPolicy:
    """Symmetrically sealed policy (unit tests of the controller only). Constellations sign with the ground key instead."""
    return _policy(valid_until, max_s).seal(POLICY_KEY)


class Constellation:
    def __init__(self, planes: int = 3, per_plane: int = 4, seed: int = 7, crypto_cfg: Optional[dict] = None,
                 node_cfg: Optional[NodeConfig] = None, link_kw: Optional[dict] = None, gateways: Iterable[str] = (),
                 autonomy_policy: Optional[AutonomyPolicy] = None, autonomy_valid_until: float = 1e9,
                 autonomy_max_s: float = 3600.0, ground_key_height: int = 6):
        self.seed = seed
        self.clock = SimClock(0.0)
        self.log = EventLog(self.clock, "sim")
        self.net = SimNetwork(self.clock, seed, self.log)
        cfg = dict(DEFAULT_POLICY)
        cfg.update(crypto_cfg or {})
        self.policy = CryptoPolicy(cfg)
        rng = random.Random(seed)
        root = bytes(rng.getrandbits(8) for _ in range(32))
        self.keystore = KeyStore(root, self.policy)
        self.ids = [f"S{p}{k}" for p in range(planes) for k in range(per_plane)]
        known = set(self.ids) | {"GROUND"}
        self.nodes: Dict[str, Node] = {}
        ncfg = node_cfg or NodeConfig()
        # Ground signs commands/policy with a hash-based PQ key; satellites hold ONLY the public key.
        self.ground_signer = LmsPrivateKey(bytes((seed * 31 + i) % 256 for i in range(32)), height=ground_key_height)
        self._verify = self.ground_signer.public.verify
        self.beacon_chain = GroundBeaconChain(bytes((seed * 17 + i * 3) % 256 for i in range(32)), length=20000)
        pol = autonomy_policy or self.make_policy(autonomy_valid_until, autonomy_max_s)
        for nid in self.ids:
            c = NodeConfig(**{**ncfg.__dict__})
            c.ground_gateway = nid in set(gateways)
            auth = MessageAuth(nid, self.keystore, self.policy, known)
            n = Node(nid, self.clock, self.log, auth, c, POLICY_KEY, pol, ground_verify=self._verify)
            self.nodes[nid] = n
            self.net.add_node(n)
        self._ground_auth = MessageAuth("GROUND", self.keystore, self.policy, known)
        kw = dict(latency_s=0.02, capacity_Bps=500_000.0, loss=0.0)
        kw.update(link_kw or {})
        self.edges: List[Tuple[str, str]] = []
        for p in range(planes):
            for k in range(per_plane):
                a = f"S{p}{k}"
                if per_plane > 2:
                    self._edge(a, f"S{p}{(k + 1) % per_plane}", kw)
                elif k == 0 and per_plane == 2:
                    self._edge(a, f"S{p}1", kw)
                if planes > 1 and (planes > 2 or p == 0):
                    self._edge(a, f"S{(p + 1) % planes}{k}", kw)
        self.ground_visible: List[str] = list(gateways)
        self.ground_on = False
        self._gcounter = 0
        self._last_beacon = -1e9

    def make_policy(self, valid_until: float = 1e9, max_s: float = 3600.0) -> AutonomyPolicy:
        """An autonomy policy bundle signed with the ground private key (consumes one signature index)."""
        pol = _policy(valid_until, max_s)
        pol.beacon_anchor = self.beacon_chain.anchor.hex()
        return pol.seal_pq(self.ground_signer.sign)

    def _edge(self, a: str, b: str, kw: dict) -> None:
        if lk(a, b) in self.net.links or a == b:
            return
        self.net.add_link(a, b, **kw)
        self.edges.append((a, b))

    def run(self, duration: float, dt: float = 0.5, sub: float = 0.05) -> None:
        end = self.clock.now() + duration
        steps_per_tick = max(1, int(round(dt / sub)))
        while self.clock.now() < end - 1e-9:
            for _ in range(steps_per_tick):
                self.clock.advance(sub)
                self.net.deliver_due()
            if self.ground_on and self.clock.now() - self._last_beacon >= 10.0:
                self._last_beacon = self.clock.now()
                for g in self.ground_visible:
                    if self.net.node_up.get(g):
                        self.ground_command(g, "ground_beacon")
            for nid in self.ids:
                self.nodes[nid].tick(self.clock.now())

    def run_until(self, pred, timeout: float, dt: float = 0.5):
        """Run until pred() is true; return elapsed sim seconds or None on timeout."""
        t0 = self.clock.now()
        while self.clock.now() - t0 < timeout:
            if pred():
                return self.clock.now() - t0
            self.run(dt)
        return self.clock.now() - t0 if pred() else None

    def settle(self, seconds: float = 30.0) -> None:
        self.run(seconds)

    def kill(self, *nodes: str) -> None:
        for n in nodes:
            self.net.kill_node(n)
            self.log.emit("fault.node_killed", "ZG-07", node=n)

    def revive(self, *nodes: str, cold: bool = True) -> None:
        for n in nodes:
            self.net.revive_node(n)
            if cold:
                self.nodes[n].restart()
            self.log.emit("fault.node_revived", "SG-15", node=n)

    def cut(self, a: str, b: str) -> None:
        self.net.set_link(a, b, False)
        self.log.emit("fault.link_cut", "ZG-05", a=a, b=b)

    def restore(self, a: str, b: str) -> None:
        self.net.set_link(a, b, True)
        self.log.emit("fault.link_restored", "ZG-10", a=a, b=b)

    def partition(self, group: Iterable[str]) -> List[Tuple[str, str]]:
        g = set(group)
        cuts = [(a, b) for a, b in self.edges if (a in g) != (b in g)]
        for a, b in cuts:
            self.net.set_link(a, b, False)
        self.log.emit("fault.partition", "ZG-08", group=sorted(g), cut_links=len(cuts))
        return cuts

    def heal(self, cuts: Iterable[Tuple[str, str]]) -> None:
        for a, b in cuts:
            self.net.set_link(a, b, True)
        self.log.emit("fault.heal", "ZG-10")

    def ground_command(self, via: str, action: str, counter: Optional[int] = None, ttl: float = 120.0,
                       conflicts_with: Optional[List[str]] = None, forge=False):
        """forge=True: garbage MAC. forge="mac_only": valid fleet MAC (attacker holds the mesh root key) but no valid
        ground signature. Beacons are MAC-only (documented limitation); every other command is signed."""
        from mesh_ref.messages import Envelope, GROUND_CMD, PROTOCOL_VERSION
        now = self.clock.now()
        if counter is None:
            self._gcounter += 1
            counter = self._gcounter
        else:
            self._gcounter = max(self._gcounter, counter)
        env = Envelope(PROTOCOL_VERSION, GROUND_CMD, "GROUND", "*", f"GROUND:{counter}", counter, now, ttl, "HIGH", 0,
                       {"action": action, "gcounter": counter, "conflicts_with": conflicts_with or []})
        if action == "ground_beacon":
            if forge == "bad_beacon":
                env.payload["bidx"], env.payload["belem"] = self._gcounter + 10_000, "ab" * 32      # fleet MAC valid, chain proof wrong
            else:
                k, el = self.beacon_chain.next_element()
                env.payload["bidx"], env.payload["belem"] = k, el.hex()
        if action != "ground_beacon" and forge != "mac_only":
            env.payload["sig"] = self.ground_signer.sign(command_message(action, counter, now, ttl, conflicts_with)).hex()
        elif forge == "mac_only":
            env.payload["sig"] = ("00" * self.ground_signer.public.sig_len)
        self._ground_auth.sign(env, now)
        if forge is True:
            env.tag = "00" * 32
        self.nodes[via].receive(env, "GROUND")
        return env

    def delivery_stats(self, msgs: Dict[str, Tuple[str, str]]) -> dict:
        ok, delays = 0, []
        for mid, (s, d) in msgs.items():
            rec = self.nodes[d].delivered.get(mid)
            if rec:
                ok += 1
                delays.append(rec["t"] - self.nodes[s].created[mid])
        n = len(msgs)
        return {"sent": n, "delivered": ok, "ratio": (ok / n) if n else 1.0,
                "mean_delay_s": (sum(delays) / len(delays)) if delays else None,
                "max_delay_s": max(delays) if delays else None}
