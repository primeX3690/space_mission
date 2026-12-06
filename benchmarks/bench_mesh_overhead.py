"""SG-20 / ZG-07: control-plane overhead and routing cost versus constellation size, for the shipped low-overhead profile
(15 s LSA refresh, 46 s max age) against the earlier fast-refresh profile (5 s / 16 s) and optional multipoint relays.

Numbers describe THIS simulation and its JSON-size message estimate, not a flight radio."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from mesh_ref.node import NodeConfig  # noqa: E402
from mesh_ref.routing import shortest_path  # noqa: E402
from sim_orchestrator.harness import Constellation  # noqa: E402

PROFILES = {"fast_refresh_5s": dict(lsa_s=5.0, lsa_max_age_s=16.0), "default_15s": dict(), "default_15s+mpr": dict(flood_mpr=True)}


def run(planes, per_plane, **cfg):
    c = Constellation(planes, per_plane, seed=1, node_cfg=NodeConfig(**cfg))
    c.settle(60)
    b0, w0 = c.net.counters["bytes"], time.time()
    c.run(60)
    n = planes * per_plane
    g = c.nodes[c.ids[0]]._graph(c.clock.now())
    t1 = time.perf_counter()
    reps = 20
    for _ in range(reps):
        for d in c.ids[1:]:                                         # average over ALL destinations (not just a near one)
            shortest_path(g, c.ids[0], d)
    dijkstra_ms = (time.perf_counter() - t1) / (reps * (n - 1)) * 1000      # measured BEFORE the failure phase below
    dead = ["S01"]; surv = [x for x in c.ids if x not in dead]
    c.kill(*dead)
    rec = c.run_until(lambda: all(not any(d in nb for nb in c.nodes[s]._graph(c.clock.now()).values() for d in dead) for s in surv), 60)
    return {"nodes": n, "idle_bytes_per_s_per_node": (c.net.counters["bytes"] - b0) / 60 / n,
            "wall_s_per_60s_sim": time.time() - w0, "dijkstra_ms": dijkstra_ms, "reconverge_s": rec}


def main(sizes=((3, 4), (5, 6), (8, 10))):
    out_rows = []
    print(f"{'profile':18} {'nodes':>5} {'idle B/s/node':>14} {'reconverge s':>13} {'dijkstra ms':>12}")
    for name, cfg in PROFILES.items():
        for p, k in sizes:
            r = run(p, k, **cfg); r["profile"] = name; out_rows.append(r)
            print(f"{name:18} {r['nodes']:5d} {r['idle_bytes_per_s_per_node']:14.0f} {r['reconverge_s']:13.1f} {r['dijkstra_ms']:12.3f}")
    out = os.path.join(os.path.dirname(__file__), "..", "reports")
    os.makedirs(out, exist_ok=True)
    json.dump(out_rows, open(os.path.join(out, "bench_mesh_overhead.json"), "w"), indent=2)
    return out_rows


if __name__ == "__main__":
    main()
