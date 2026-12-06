"""One satellite's mesh agent (reference implementation).

Neighbour discovery, link quality, link-state flooding, routing, store-carry-forward, failure detection, partition
awareness, lease election, ground-link/autonomy, message authentication and the event log."""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Set

from . import crypto
from .autonomy import AutonomyController, AutonomyPolicy, GroundLink, command_message
from .beacon_chain import BeaconVerifier
from .eventlog import EventLog
from .leader import Lease, LeaseElection, has_quorum
from .membership import ALIVE, FAILED, FailureDetector, UNREACHABLE
from .messages import ACK, DATA, GROUND_CMD, HELLO, LEASE, PROTOCOL_VERSION, Envelope
from .partition_policy import authority as _authority
from .routing import build_graph, components, next_hop, shortest_path
from .store_forward import StoreCarryForward


@dataclass
class NodeConfig:
    hello_s: float = 2.0
    neighbor_timeout_s: float = 7.0
    lsa_s: float = 15.0                      # periodic refresh only; topology CHANGES are flooded immediately (triggered LSA)
    lsa_max_age_s: float = 46.0              # >= 3x refresh so one lost refresh never ages a live node out
    lease_s: float = 9.0
    default_ttl_s: float = 600.0
    max_hops: int = 24
    store_bytes: int = 256_000
    store_packets: int = 512
    ground_timeout_s: float = 60.0
    ground_gateway: bool = False
    leader_eligible: bool = True
    require_signed_commands: bool = True     # fail closed: no verifier => ground commands are refused
    require_chained_beacons: bool = True     # fail closed: beacons must prove knowledge of the hash-chain seed
    encrypt_payload: bool = False            # end-to-end AEAD for DATA payloads (SG-17); off by default
    reliable_retries: int = 6                # max retransmissions for reliable DATA
    reliable_backoff_s: float = 6.0
    flood_mpr: bool = False                  # multipoint-relay flooding (RFC 3626 idea): only selected relays re-flood


class Node:
    def __init__(self, nid: str, clock, log: EventLog, auth: crypto.MessageAuth, cfg: Optional[NodeConfig] = None,
                 policy_key: bytes = b"\0" * 32, autonomy_policy: Optional[AutonomyPolicy] = None,
                 ground_key: bytes = b"\1" * 32, ground_verify=None):
        self.id = nid
        self.mac_profile = auth.policy.mesh_mac_profile
        self.clock = clock
        self.log = log
        self.auth = auth
        self.cfg = cfg or NodeConfig()
        self.net = None
        self.incarnation = 0
        self.lsa_seq = 0
        self.neighbors: Dict[str, dict] = {}
        self.lsdb: Dict[str, dict] = {}
        self._last_hello = -1e9
        self._last_lsa = -1e9
        self._last_nbr_set: Set[str] = set()
        self.store = StoreCarryForward(self.cfg.store_bytes, self.cfg.store_packets)
        self.detector = FailureDetector()
        self.election = LeaseElection(nid, self.cfg.lease_s)
        self.ground = GroundLink(self.cfg.ground_timeout_s)
        self._anchor_hex = ""
        self.ground_verify = ground_verify       # callable(message, signature)->bool using the ground PUBLIC key
        self.autonomy = AutonomyController(nid, autonomy_policy, policy_key, self.ground, log, policy_verify=ground_verify)
        self.beacon_verifier: Optional[BeaconVerifier] = None
        self._sync_beacon_anchor()
        self.committed: Set[str] = {nid}
        self.delivered: Dict[str, dict] = {}
        self.created: Dict[str, float] = {}
        self.dropped: List[dict] = []
        self.verdicts: Dict[str, str] = {}
        self.partition_id: Optional[str] = None
        self.in_minority = False
        self.on_deliver: Optional[Callable[[Envelope, float], None]] = None
        self.two_hop: Dict[str, Set[str]] = {}       # neighbour -> that neighbour's neighbours (from its HELLO)
        self.selected_by: Dict[str, bool] = {}       # neighbour -> did it select ME as a multipoint relay?
        self.mprs: Set[str] = set()                  # neighbours I selected as my relays
        self.pending: Dict[str, dict] = {}       # reliable DATA awaiting an end-to-end ACK, keyed by rid
        self.stats = {"rx_rejected": 0, "forwarded": 0, "dup": 0, "ttl_drop": 0, "hop_drop": 0,
                      "retx": 0, "acks_rx": 0, "acks_tx": 0, "giveups": 0, "decrypt_fail": 0}

    # ------------------------------------------------------------------ tick
    def tick(self, now: float) -> None:
        if not self.net.node_up.get(self.id, False):
            return
        for n in list(self.neighbors):          # stale peer status expires (ZG-03, ZG-11)
            if now - self.neighbors[n]["last"] > self.cfg.neighbor_timeout_s:
                del self.neighbors[n]
                self.two_hop.pop(n, None)
                self.selected_by.pop(n, None)
                self.log.emit("neighbor.expired", "ZG-03", node=self.id, peer=n)
        if now - self._last_hello >= self.cfg.hello_s:
            self._last_hello = now
            hello_body: dict = {}
            if self.cfg.flood_mpr:
                self.mprs = self._compute_mprs()
                hello_body = {"nbrs": sorted(self.neighbors), "mprs": sorted(self.mprs)}
            for n in self.net.physical_neighbors(self.id, now):
                self._send(self._make(HELLO, n, hello_body, ttl=self.cfg.hello_s * 3, priority="HIGH"), n)
            for n, rec in self.neighbors.items():
                if now - rec["last"] > self.cfg.hello_s * 1.5:
                    rec["q"] *= 0.85
        nbr_set = set(self.neighbors)
        if nbr_set != self._last_nbr_set or now - self._last_lsa >= self.cfg.lsa_s:
            if nbr_set != self._last_nbr_set:
                self.log.emit("topology.local_change", "ZG-04", node=self.id,
                              added=sorted(nbr_set - self._last_nbr_set), removed=sorted(self._last_nbr_set - nbr_set))
            self._originate_lsa(now)
            self._last_nbr_set = nbr_set
        self._update_views(now)
        lease = self.election.maybe_claim(now, set(self._component(now)), {self.id} if self.cfg.leader_eligible else set())
        if lease is not None:
            self._flood(self._make(LEASE, "*", {"term": lease.term, "leader": lease.leader, "expiry": lease.expiry},
                                   ttl=self.cfg.lease_s, priority="HIGH"))
            if lease.term == self.election.highest_term and self.election._last_renew == now:
                self.log.emit("leader.claim", "ZG-12", node=self.id, term=lease.term, quorum=not self.in_minority)
        if len(self.store):
            for e in self.store.purge_expired(now):
                self.log.emit("data.expired_in_store", "ZG-06", node=self.id, msg=e.msg_id, prio=e.priority)
            sent = self.store.drain(now, lambda e: self._route_out(e, store_on_fail=False))
            for e in sent:
                self.log.emit("data.released_from_store", "ZG-06", node=self.id, msg=e.msg_id)
        self._retransmit_due(now)
        self.autonomy.update(now)
        self.autonomy.process_staged(now)

    # ------------------------------------------------------------------ helpers
    def _next_id(self) -> str:
        return f"{self.id}:{self.incarnation}:{self.auth.next_counter()}"

    def _make(self, mtype: str, dst: str, payload: dict, ttl: Optional[float] = None, priority: str = "NORMAL",
              msg_id: Optional[str] = None, encrypt: bool = False) -> Envelope:
        now = self.clock.now()
        msg_id = msg_id or self._next_id()
        body = dict(payload)
        if encrypt and self.cfg.encrypt_payload and dst not in ("*", self.id):
            # End-to-end AEAD: forwarders see only ciphertext. The header fields are bound as associated data so a
            # ciphertext cannot be replayed under a different sender/destination/id. "_rid" stays in clear (not secret).
            ep = self.auth.ks.epoch_at(now)
            rid = body.pop("_rid", None)
            blob = crypto.aead_seal(self.auth.ks.pair_key(self.id, dst, ep), json.dumps(body, sort_keys=True).encode(),
                                    f"{self.id}|{dst}|{msg_id}".encode())
            body = {"_enc": base64.b64encode(blob).decode(), "_ek": ep}
            if rid is not None:
                body["_rid"] = rid
        env = Envelope(PROTOCOL_VERSION, mtype, self.id, dst, msg_id, 0, now,
                       ttl if ttl is not None else self.cfg.default_ttl_s, priority, 0, body, profile=self.mac_profile)
        env.counter = int(msg_id.rsplit(":", 1)[1])
        return self.auth.sign(env, now)

    def _send(self, env: Envelope, nxt: str) -> bool:
        return self.net.transmit(self.id, nxt, env)

    def _flood(self, env: Envelope, except_peer: Optional[str] = None) -> None:
        env.hops += 1
        for n in self.neighbors:
            if n != except_peer:
                self._send(env, n)

    def _compute_mprs(self) -> Set[str]:
        """Greedy multipoint-relay selection: a small subset of neighbours that together reach every 2-hop neighbour.
        With no 2-hop information the empty set means 'unknown' and receivers fall back to plain flooding."""
        n1 = set(self.neighbors)
        n2: Set[str] = set()
        for n in n1:
            n2 |= self.two_hop.get(n, set())
        n2 -= n1 | {self.id}
        mprs: Set[str] = set()
        uncovered = set(n2)
        for x in sorted(n2):                                   # a 2-hop node reachable through ONE neighbour forces that relay
            via = [n for n in n1 if x in self.two_hop.get(n, set())]
            if len(via) == 1:
                mprs.add(via[0])
        for m in mprs:
            uncovered -= self.two_hop.get(m, set())
        while uncovered:
            best = max(sorted(n1 - mprs), key=lambda n: len(self.two_hop.get(n, set()) & uncovered), default=None)
            if best is None or not (self.two_hop.get(best, set()) & uncovered):
                break
            mprs.add(best)
            uncovered -= self.two_hop.get(best, set())
        return mprs

    def _flood_forward(self, env: Envelope, prev_hop: str) -> None:
        """Re-flood a received flood message. With MPR flooding only neighbours that selected this node as a relay
        forward it; a neighbour that has not advertised relays yet is treated as having selected everyone (safe default)."""
        if self.cfg.flood_mpr and not self.selected_by.get(prev_hop, True):
            self.stats["flood_suppressed"] = self.stats.get("flood_suppressed", 0) + 1
            return
        self._flood(env, except_peer=prev_hop)

    # ------------------------------------------------------------------ link state
    def _link_cost(self, rec: dict) -> float:
        return max(rec.get("delay", 0.02), 0.001) / max(rec["q"], 0.1) + 0.001

    def _originate_lsa(self, now: float) -> None:
        self.lsa_seq += 1
        links = {n: round(self._link_cost(r), 6) for n, r in self.neighbors.items()}
        self.lsdb[self.id] = {"inc": self.incarnation, "seq": self.lsa_seq, "t_origin": now, "links": links}
        self._last_lsa = now
        self._flood(self._make("LSA", "*", {"origin": self.id, "inc": self.incarnation, "seq": self.lsa_seq,
                                            "t_origin": now, "links": links}, ttl=self.cfg.lsa_max_age_s, priority="HIGH"))

    def _graph(self, now: float):
        return build_graph(self.lsdb, now, self.cfg.lsa_max_age_s)

    def _component(self, now: float) -> List[str]:
        for c in components(self._graph(now)):
            if self.id in c:
                return c
        return [self.id]

    def _update_views(self, now: float) -> None:
        self.detector.observe_lsdb({o: r for o, r in self.lsdb.items()})
        comp = set(self._component(now))
        known = set(self.lsdb) | set(self.detector.history) | self.committed
        for x in sorted(known - {self.id}):
            v = self.detector.classify(x, now, self.lsdb, comp, self.cfg.lsa_max_age_s)
            if self.verdicts.get(x) != v.state:
                self.verdicts[x] = v.state
                self.log.emit("membership.verdict", "SG-10", node=self.id, peer=x, state=v.state,
                              confidence=round(v.confidence, 3), confirmers=v.confirmers)
        self.committed |= comp
        pid = min(comp)
        if pid != self.partition_id:
            old = self.partition_id
            self.partition_id = pid
            self.log.emit("partition.view", "ZG-08", node=self.id, partition=pid, size=len(comp), prev=old,
                          committed=len(self.committed))
        was = self.in_minority
        quorum = has_quorum(len(comp), len(self.committed))
        self.in_minority = not quorum
        if self.in_minority != was:
            self.log.emit("partition.quorum", "ZG-09", node=self.id, has_quorum=quorum, size=len(comp),
                          committed=len(self.committed))
        for x, st in list(self.verdicts.items()):
            if st == FAILED and quorum and x in self.committed:
                self.committed.discard(x)
                self.log.emit("membership.removed", "ZG-10", node=self.id, peer=x)

    # ------------------------------------------------------------------ data plane
    def send_data(self, dst: str, payload: dict, priority: str = "NORMAL", ttl: Optional[float] = None,
                  reliable: bool = False) -> str:
        """Send application data. reliable=True adds end-to-end ACK + bounded retransmission (exponential backoff);
        it still gives no guarantee: after the TTL or the retry budget the sender gives up and logs it."""
        now = self.clock.now()
        rid = None
        body = dict(payload)
        mid = self._next_id()
        if reliable and dst != self.id:
            rid = mid
            body["_rid"] = rid
        env = self._make(DATA, dst, body, ttl=ttl, priority=priority, msg_id=mid, encrypt=True)
        self.created[env.msg_id] = now
        self.log.emit("data.created", "ZG-05", node=self.id, msg=env.msg_id, dst=dst, prio=priority, reliable=bool(rid))
        if rid is not None:
            self.pending[rid] = {"dst": dst, "payload": body, "priority": priority, "ttl": env.ttl_s,
                                 "deadline": now + env.ttl_s, "attempts": 0, "next": now + self.cfg.reliable_backoff_s}
        if dst == self.id:
            self._deliver(env, now)
        else:
            self._route_out(env, store_on_fail=True)
        return env.msg_id

    def _retransmit_due(self, now: float) -> None:
        for rid, p in list(self.pending.items()):
            if now >= p["deadline"] or p["attempts"] >= self.cfg.reliable_retries:
                if now >= p["deadline"] or now >= p["next"]:
                    del self.pending[rid]
                    self.stats["giveups"] += 1
                    self.log.emit("data.reliable_giveup", "ZG-05", node=self.id, rid=rid, attempts=p["attempts"])
                continue
            if now < p["next"]:
                continue
            p["attempts"] += 1
            p["next"] = now + min(60.0, self.cfg.reliable_backoff_s * (2 ** p["attempts"]))
            if any(e.payload.get("_rid") == rid for e in self.store._q):
                continue                              # a copy is already buffered locally and will be released on its own
            env = self._make(DATA, p["dst"], p["payload"], ttl=max(p["deadline"] - now, 1.0), priority=p["priority"], encrypt=True)
            self.stats["retx"] += 1
            self.log.emit("data.retransmit", "ZG-05", node=self.id, rid=rid, attempt=p["attempts"])
            self._route_out(env, store_on_fail=True)

    def _route_out(self, env: Envelope, store_on_fail: bool) -> bool:
        now = self.clock.now()
        if env.expired(now):
            self.dropped.append({"msg": env.msg_id, "why": "expired"})
            return False
        if env.hops >= self.cfg.max_hops:
            self.stats["hop_drop"] += 1
            return False
        nh = next_hop(self._graph(now), self.id, env.dst, avoid=env.via or None)
        if nh is not None and nh in self.neighbors:
            env.hops += 1
            if self._send(env, nh):
                return True
            env.hops -= 1                                   # attempt failed: do not count the hop
        if store_on_fail:
            ok = self.store.enqueue(env, now)
            self.log.emit("data.stored" if ok else "data.store_rejected", "ZG-06", node=self.id, msg=env.msg_id,
                          prio=env.priority)
        return False

    def _decrypt(self, env: Envelope) -> Optional[dict]:
        p = env.payload
        if "_enc" not in p:
            return {k: v for k, v in p.items() if not k.startswith("_")}
        try:
            key = self.auth.ks.pair_key(env.src, self.id, int(p["_ek"]))
            plain = crypto.aead_open(key, base64.b64decode(p["_enc"]), f"{env.src}|{self.id}|{env.msg_id}".encode())
            return json.loads(plain)
        except Exception:
            return None

    def _deliver(self, env: Envelope, now: float) -> None:
        rid = env.payload.get("_rid")
        key = rid or env.msg_id
        if key in self.delivered:
            self.stats["dup"] += 1
            if rid:
                self._send_ack(env.src, rid)          # the earlier ACK may have been lost: re-acknowledge, never re-deliver
            return
        plain = self._decrypt(env)
        if plain is None:
            self.stats["decrypt_fail"] += 1
            self.log.emit("security.rejected", "SG-17", node=self.id, src=env.src, mtype=env.mtype, reason="DECRYPT_FAIL", via="-")
            return
        rec = {"t": now, "src": env.src, "hops": env.hops, "prio": env.priority, "payload": plain}
        self.delivered[key] = rec
        if env.msg_id != key:
            self.delivered[env.msg_id] = rec
        self.log.emit("data.delivered", "ZG-05", node=self.id, msg=key, src=env.src, hops=env.hops)
        if rid:
            self._send_ack(env.src, rid)
        if self.on_deliver:
            self.on_deliver(env, now)

    def _send_ack(self, dst: str, rid: str) -> None:
        self.stats["acks_tx"] += 1
        self._route_out(self._make(ACK, dst, {"rid": rid}, ttl=180.0, priority="HIGH"), store_on_fail=True)

    # ------------------------------------------------------------------ receive
    def receive(self, env: Envelope, prev_hop: str) -> None:
        now = self.clock.now()
        mode = "window" if env.mtype == HELLO else "id_cache"
        res = self.auth.verify(env, now, replay_mode=mode, allow_revisits=3 if env.mtype in (DATA, ACK) else 0)
        if res == crypto.REPLAY and env.mtype in ("LSA", LEASE, GROUND_CMD) and now - env.t_sent < 15.0:
            # Flooding legitimately delivers a *fresh* message over several paths; duplicates of OLD messages
            # (outside the flood window) fall through and are logged as possible replay attacks.
            self.stats["dup_flood"] = self.stats.get("dup_flood", 0) + 1
            return
        if res != crypto.OK:
            self.stats["rx_rejected"] += 1
            self.log.emit("security.rejected", "SG-17", node=self.id, src=env.src, mtype=env.mtype, reason=res, via=prev_hop)
            return
        if env.mtype == HELLO:
            if "mprs" in env.payload:
                self.two_hop[prev_hop] = set(env.payload.get("nbrs", []))
                self.selected_by[prev_hop] = self.id in env.payload["mprs"]
            rec = self.neighbors.get(prev_hop)
            delay = max(now - env.t_sent, 0.0)
            if rec is None:
                self.neighbors[prev_hop] = {"last": now, "q": 0.6, "delay": delay}
                self.log.emit("neighbor.up", "ZG-03", node=self.id, peer=prev_hop)
            else:
                rec["last"] = now
                rec["q"] = min(1.0, rec["q"] * 0.8 + 0.2)
                rec["delay"] = 0.7 * rec["delay"] + 0.3 * delay
        elif env.mtype == "LSA":
            self._on_lsa(env, prev_hop, now)
        elif env.mtype == LEASE:
            p = env.payload
            if self.election.on_lease(Lease(p["term"], p["leader"], p["expiry"]), now):
                self._flood_forward(env, prev_hop)
        elif env.mtype == DATA:
            if env.dst == self.id:
                self._deliver(env, now)
            else:
                self.stats["forwarded"] += 1
                env.via = prev_hop
                self._route_out(env, store_on_fail=True)
        elif env.mtype == ACK:
            if env.dst == self.id:
                if self.pending.pop(env.payload.get("rid"), None) is not None:
                    self.stats["acks_rx"] += 1
                    self.log.emit("data.acked", "ZG-05", node=self.id, rid=env.payload.get("rid"))
            else:
                env.via = prev_hop
                self._route_out(env, store_on_fail=True)
        elif env.mtype == GROUND_CMD:
            self._on_ground_cmd(env, prev_hop, now)

    def _on_lsa(self, env: Envelope, prev_hop: str, now: float) -> None:
        p = env.payload
        o = p["origin"]
        cur = self.lsdb.get(o)
        newer = cur is None or (p["inc"], p["seq"]) > (cur["inc"], cur["seq"])
        if o == self.id:
            return
        if newer and now - p["t_origin"] <= self.cfg.lsa_max_age_s:
            self.lsdb[o] = {"inc": p["inc"], "seq": p["seq"], "t_origin": p["t_origin"], "links": dict(p["links"])}
            self._flood_forward(env, prev_hop)

    def _sync_beacon_anchor(self) -> None:
        pol = self.autonomy.policy
        if pol is not None and pol.beacon_anchor and (self.beacon_verifier is None or
                                                       self._anchor_hex != pol.beacon_anchor):
            self.beacon_verifier = BeaconVerifier(bytes.fromhex(pol.beacon_anchor))
            self._anchor_hex = pol.beacon_anchor

    def _beacon_ok(self, env: Envelope) -> bool:
        self._sync_beacon_anchor()
        if self.beacon_verifier is None:
            return not self.cfg.require_chained_beacons
        try:
            return self.beacon_verifier.accept(int(env.payload["bidx"]), bytes.fromhex(env.payload["belem"]))
        except (KeyError, ValueError, TypeError):
            return False

    def _on_ground_cmd(self, env: Envelope, prev_hop: str, now: float) -> None:
        cmd = dict(env.payload)
        cmd.update({"t_sent": env.t_sent, "ttl_s": env.ttl_s, "counter": env.payload.get("gcounter", env.counter),
                    "id": env.msg_id})
        authentic = env.src == "GROUND"       # passed MessageAuth AND is the provisioned ground identity
        if authentic and cmd.get("action") == "ground_beacon":
            authentic = self._beacon_ok(env)  # the fleet MAC alone proves nothing about ground: demand the chain element
        if authentic and cmd.get("action") != "ground_beacon":
            # Commands additionally need an asymmetric signature: the shared mesh key proves "someone in the fleet",
            # the signature proves "ground". Without a verifier configured we fail closed.
            sig = env.payload.get("sig", "")
            msg = command_message(cmd.get("action", ""), env.payload.get("gcounter", env.counter), env.t_sent, env.ttl_s,
                                  env.payload.get("conflicts_with", []))
            if self.ground_verify is not None:
                try:
                    authentic = bool(sig) and self.ground_verify(msg, bytes.fromhex(sig))
                except ValueError:
                    authentic = False
            else:
                authentic = not self.cfg.require_signed_commands
        self.autonomy.receive_ground_command(cmd, now, authentic)
        self._flood_forward(env, prev_hop)

    def can_exercise(self, level: str) -> tuple:
        now = self.clock.now()
        ok, why = _authority(level, now, not self.in_minority, self.election.leader_at(now))
        if not ok:
            self.log.emit("authority.denied", "ZG-09", node=self.id, level=level, reason=why)
        return ok, why

    def restart(self) -> None:
        """Cold restart: new incarnation, volatile state cleared (rejoin tests)."""
        self.incarnation += 1
        self.lsa_seq = 0
        self.neighbors.clear()
        self.lsdb.clear()
        self._last_nbr_set = set()
        self.verdicts.clear()
        self.auth.replay.reset("*")
        self.election = LeaseElection(self.id, self.cfg.lease_s)
        self.log.emit("node.restart", "SG-15", node=self.id, incarnation=self.incarnation)
