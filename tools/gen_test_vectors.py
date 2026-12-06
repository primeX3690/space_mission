"""Generate language-neutral conformance vectors from the Python reference (the executable spec). The Rust crate
(core_swarm_mesh/tests/conformance.rs) must reproduce every vector exactly. `--check` verifies committed files are current."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from mesh_ref.crypto import CryptoPolicy, DEFAULT_POLICY, KeyStore, ReplayWindow  # noqa: E402
from mesh_ref.leader import Lease, has_quorum  # noqa: E402
from mesh_ref.messages import Envelope  # noqa: E402
from mesh_ref.partition_policy import authority  # noqa: E402
from mesh_ref.reconcile import Fenced, Versioned, merge_fenced, merge_lww  # noqa: E402
from mesh_ref.autonomy import AUTONOMOUS, HANDOVER, NOMINAL, SAFE, next_mode  # noqa: E402
from mesh_ref.routing import next_hop, shortest_path  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "..", "shared", "test_vectors")
ROOT_KEY = bytes(range(32))


def vectors():
    ks = KeyStore(ROOT_KEY, CryptoPolicy({**DEFAULT_POLICY, "key_rotation_s": 100.0}))
    envs = []
    for i, (prof, payload) in enumerate([("SYM-HMAC-SHA3-256-v1", {"v": 1, "_ep": 0}), ("SYM-HMAC-SHA2-256-v1", {"a": [1, 2], "_ep": 1})]):
        e = Envelope(1, "DATA", "A", "B", f"A:0:{i + 1}", i + 1, 12.5 + i, 60.0, "HIGH", 3, payload, prof)
        ep = payload["_ep"]
        dig = hashlib.sha3_256 if "SHA3" in prof else hashlib.sha256
        envs.append({"profile": prof, "epoch": ep,
                     "envelope": {k: getattr(e, k) for k in ("version", "mtype", "src", "dst", "msg_id", "counter", "t_sent", "ttl_s",
                                                             "priority", "hops", "payload", "profile")},
                     "signing_bytes_hex": e.signing_bytes().hex(), "key_hex": ks.key("A", ep).hex(),
                     "tag_hex": hmac.new(ks.key("A", ep), e.signing_bytes(), dig).hexdigest()})
    w = ReplayWindow(8)
    replay = {"width": 8, "steps": [{"src": s, "counter": c, "accepted": w.check_and_update(s, c)}
                                    for s, c in [("A", c) for c in (10, 8, 8, 1, 30, 10, 29, 22, 21)]]}
    g = {"A": {"B": 1.0, "C": 5.0}, "B": {"A": 1.0, "D": 1.0}, "C": {"A": 5.0, "D": 1.0}, "D": {"B": 1.0, "C": 1.0}, "E": {}}
    routes = []
    for s, d in (("A", "D"), ("A", "C"), ("D", "A"), ("A", "E"), ("B", "C")):
        r = shortest_path(g, s, d)
        routes.append({"src": s, "dst": d, "cost": r[0] if r else None, "path": r[1] if r else None})
    hops = [{"src": s_, "dst": d_, "avoid": av, "next": next_hop(g, s_, d_, av)}
            for s_, d_, av in (("B", "A", None), ("B", "A", "A"), ("A", "D", "B"), ("A", "D", "C"), ("D", "A", "B"), ("A", "E", None))]
    modes = []
    for cur in (NOMINAL, AUTONOMOUS, SAFE, HANDOVER):
        for lost in (False, True):
            for pol in (True, False):
                for el in (0.0, 200.0):
                    for crit in (False, True):
                        for staged, ops in ((False, False), (True, False), (False, True)):
                            modes.append({"cur": cur, "ground_lost": lost, "policy_valid": pol, "elapsed_s": el, "max_s": 100.0,
                                          "critical": crit, "staged": staged, "safe_ops": ops,
                                          "next": next_mode(cur, lost, pol, el, 100.0, crit, staged, ops)})
    lww_a = {"mode": Versioned("A", (5.0, 0, "n1")), "x": Versioned(1, (1.0, 0, "n1"))}
    lww_b = {"mode": Versioned("B", (5.0, 0, "n2")), "y": Versioned(2, (2.0, 1, "n2"))}
    m, _ = merge_lww(lww_a, lww_b)
    fm, _ = merge_fenced({"t": Fenced("S1", 3, (999.0, 0, "S1"))}, {"t": Fenced("S2", 4, (10.0, 0, "S2"))})
    leases = [(Lease(1, "M", 9), Lease(1, "C", 9)), (Lease(2, "X", 9), Lease(1, "A", 9)), (Lease(1, "B", 9), Lease(1, "B", 9)),
              (Lease(1, "S1", 9), Lease(1, "S10", 9)), (Lease(3, "Z", 9), Lease(2, "A", 9))]
    pk = lambda d: {k: [v.value, list(v.hlc)] for k, v in sorted(d.items())}
    return {
        "hkdf_sha3_256": [{"root_hex": ROOT_KEY.hex(), "info": f"astroevo/mesh/v1|{n}|{e}", "key_hex": ks.key(n, e).hex()}
                          for n, e in (("A", 0), ("A", 1), ("B", 0), ("S12", 7))],
        "envelope_auth": envs, "replay_window": replay, "routing": {"graph": g, "cases": routes, "next_hop": hops},
        "autonomy_modes": modes,
        "lww_merge": {"a": pk(lww_a), "b": pk(lww_b), "merged": pk(m)},
        "fenced_merge": {"a": {"t": ["S1", 3, [999.0, 0, "S1"]]}, "b": {"t": ["S2", 4, [10.0, 0, "S2"]]},
                         "merged": {"t": [fm["t"].owner, fm["t"].token, list(fm["t"].hlc)]}},
        "lease_order": [{"a": [a.term, a.leader], "b": [b.term, b.leader], "a_beats_b": a.key() > b.key(), "equal": a.key() == b.key()} for a, b in leases],
        "quorum": [{"component": c, "committed": t, "has_quorum": has_quorum(c, t)} for c, t in ((7, 12), (6, 12), (1, 1), (0, 0), (2, 3), (1, 3))],
        "authority": [{"level": lv, "quorum": q, "leader": ld, "allowed": authority(lv, 0.0, q, ld)[0], "reason": authority(lv, 0.0, q, ld)[1]}
                      for lv in ("LOCAL", "COORDINATED", "EXCLUSIVE") for q in (False, True) for ld in (None, "S1")],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "conformance.json")
    text = json.dumps(vectors(), indent=1, sort_keys=True) + "\n"
    if a.check:
        ok = os.path.exists(path) and open(path).read() == text
        print("vectors up to date" if ok else "vectors STALE: run tools/gen_test_vectors.py")
        return 0 if ok else 1
    open(path, "w").write(text)
    print("wrote", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
