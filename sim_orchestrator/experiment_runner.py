"""Run one scenario end-to-end and evaluate its checks (ZG-16, SG-20)."""
from __future__ import annotations

import math
import operator
import random
from typing import Any, Dict, List, Optional

from mesh_ref.node import NodeConfig
from . import metrics as metrics_mod
from .config import config_hash
from .event_injector import EventInjector
from .harness import Constellation
from .node_registry import NodeRegistry
from .scenario_loader import load_scenario

OPS = {">=": operator.ge, "<=": operator.le, "==": operator.eq, ">": operator.gt, "<": operator.lt, "!=": operator.ne}


class ScenarioRunner:
    def __init__(self, spec: Dict[str, Any], seed: Optional[int] = None):
        self.spec = spec
        cs = spec["constellation"]
        self.seed = seed if seed is not None else cs.get("seed", 7)
        nc = NodeConfig(**spec.get("node", {}))
        self.c = Constellation(cs["planes"], cs["per_plane"], seed=self.seed, node_cfg=nc, link_kw=cs.get("link"),
                               gateways=cs.get("gateways", []), crypto_cfg=spec.get("crypto"),
                               autonomy_valid_until=spec.get("autonomy", {}).get("valid_until", 1e9),
                               autonomy_max_s=spec.get("autonomy", {}).get("max_autonomous_s", 3600.0))
        for nid, prof in spec.get("node_mac_profiles", {}).items():
            self.c.nodes[nid].mac_profile = prof
        self.truth = NodeRegistry(self.c.ids)
        self.msgs: Dict[str, tuple] = {}
        self.count_priorities = set(spec.get("count_priorities", ["CRITICAL", "HIGH", "NORMAL", "DEFERRABLE"]))
        self.first_fault_t = None
        self.recovery_time_s = None
        self.partition_start = self.partition_end = self.heal_t = None
        self.rejoin_time_s = None
        self.single_leader_after_heal = None
        self.minority_exclusive_denied = None
        self.majority_exclusive_allowed = None
        self.unauthorized_allowed = 0
        self.ground_off_t = None
        self.replays_injected = self.forgeries_injected = 0
        self.grid = None
        self.bridge = None
        self.cut_edges: list = []
        self.min_soc_seen = 1.0
        self.max_temp_seen = -1e9
        self.thermal_violations = 0
        self.soc_floor_violations = 0
        if "grid" in spec:
            self._build_grid(spec["grid"])
        self.inj = EventInjector(self)
        self.rng = random.Random(self.seed)

    def _build_grid(self, g: Dict[str, Any]) -> None:
        from space_grid_os.resource_state import ResourceState
        from space_grid_os.system import build_grid
        from .resource_bridge import ResourceBridge
        base = dict(cpu_total=4.0, solar_w=500.0, battery_wh=100.0, battery_capacity_wh=100.0, base_load_w=5.0)
        base.update(g.get("node", {}))
        states = []
        for nid in self.c.ids:
            kw = dict(base)
            kw.update(g.get("overrides", {}).get(nid, {}))
            if "eclipses" in kw:
                kw["eclipses"] = [tuple(x) for x in kw["eclipses"]]
            for k in ("payload_caps", "permissions"):
                if k in kw:
                    kw[k] = set(kw[k])
            states.append(ResourceState(node=nid, t=0.0, **kw))
        self.grid = build_grid(self.c.log, states, lease_ttl_s=g.get("lease_ttl_s", 60.0), protect=g.get("protect", True))
        self.bridge = ResourceBridge(self.c, self.grid, g.get("observer", self.c.ids[0])) if g.get("mesh_coupled", False) else None

    def forged_accepted(self) -> int:
        return sum(1 for n in self.c.nodes.values() for mid in n.delivered if mid.startswith("FORGED"))

    def replays_applied(self) -> int:
        n = 0
        for node in self.c.nodes.values():
            ids = [x["id"] for x in node.autonomy.applied]
            n += len(ids) - len(set(ids))
        return n

    def _refresh_grid_state(self, dt: float = 1.0) -> None:
        """Physical resource dynamics for every live node (same equations the budgets project forward)."""
        if self.grid is None:
            return
        from space_grid_os.power_budget import CHARGE_EFF, DISCHARGE_EFF
        now = self.c.clock.now()
        for rs in self.grid.registry.state.values():
            if self.grid.registry.status.get(rs.node) in ("DOWN",):
                continue
            rs.t = now
            run = self.grid.registry.allocs(rs.node)
            gen = 0.0 if rs.in_eclipse(now) else rs.solar_w
            net = gen - rs.base_load_w - sum(a.power_w for a in run)
            rs.battery_wh += (net * CHARGE_EFF if net > 0 else net / DISCHARGE_EFF) * dt / 3600.0
            rs.battery_wh = max(0.0, min(rs.battery_capacity_wh, rs.battery_wh))
            heat = rs.base_load_w * 0.8 + sum(a.heat_w for a in run)
            t_ss = rs.ambient_c + rs.thermal_r_k_per_w * heat
            rs.temp_c = t_ss + (rs.temp_c - t_ss) * math.exp(-dt / rs.thermal_tau_s)
            self.min_soc_seen = min(self.min_soc_seen, rs.soc())
            self.max_temp_seen = max(self.max_temp_seen, rs.temp_c)
            if rs.temp_c > rs.temp_limit_c:
                self.thermal_violations += 1
            if rs.soc() < self.grid.policy.hard_soc_floor - 1e-12:
                self.soc_floor_violations += 1

    def run(self) -> Dict[str, Any]:
        spec, c = self.spec, self.c
        c.settle(spec.get("settle_s", 45.0))
        if spec.get("ground_present", False):
            c.ground_on = True
            c.run(spec.get("ground_settle_s", 70.0))
        t0 = c.clock.now()
        events = list(spec.get("events", []))
        traffic = spec.get("traffic")
        next_tx = t0
        end = t0 + spec["duration_s"]
        step = 1.0
        last_bridge = -1e9
        while c.clock.now() < end - 1e-9:
            rel = c.clock.now() - t0
            while events and events[0]["t"] <= rel + 1e-9:
                self.inj.apply(events.pop(0))
            if traffic and rel >= traffic.get("start_s", 0) and c.clock.now() >= next_tx and rel <= traffic.get("stop_s", 1e18):
                self._traffic(traffic)
                next_tx = c.clock.now() + traffic.get("spacing_s", 1.0)
            c.run(step)
            self._refresh_grid_state(step)
            if self.bridge and c.clock.now() - last_bridge >= 5.0:
                self.bridge.step()
                last_bridge = c.clock.now()
            elif self.grid is not None and self.bridge is None:
                self.grid.scheduler.step(c.clock.now())
                self.grid.recovery.tick(c.clock.now())
                if self.grid.scheduler.degradation:
                    self.grid.degradation.evaluate(c.clock.now())
            self._track_recovery()
            self._track_rejoin()
            self._probe_authority()
        self._finalize()
        return self._evaluate(metrics_mod.collect(self))

    def _traffic(self, tr: Dict[str, Any]) -> None:
        pool = [n for n in (tr.get("pool") or self.truth.alive()) if n in self.truth.alive()]
        if len(pool) < 2:
            return
        s, d = self.rng.sample(pool, 2)
        pr = tr.get("priority", "NORMAL")
        mid = self.c.nodes[s].send_data(d, {"k": 1}, priority=pr, ttl=tr.get("ttl_s"), reliable=tr.get("reliable", False))
        self.msgs[mid] = (s, d, pr)

    def _track_recovery(self) -> None:
        if self.first_fault_t is None or self.recovery_time_s is not None:
            return
        dead = list(self.truth.dead)
        now = self.c.clock.now()
        surv = self.truth.alive()
        if dead:
            # reconverged = no survivor still has a usable (bidirectionally advertised) edge to a dead node
            if all(not any(d in nbrs for nbrs in self.c.nodes[s]._graph(now).values() for d in dead) for s in surv):
                self.recovery_time_s = now - self.first_fault_t
        elif self.cut_edges:
            if all(all(b not in self.c.nodes[s]._graph(now).get(a, {}) and a not in self.c.nodes[s]._graph(now).get(b, {})
                       for a, b in self.cut_edges) for s in surv):
                self.recovery_time_s = now - self.first_fault_t

    def _track_rejoin(self) -> None:
        if self.heal_t is None or self.rejoin_time_s is not None:
            return
        now = self.c.clock.now()
        leaders = {n.election.leader_at(now) for n in self.c.nodes.values()}
        if len(leaders) == 1 and None not in leaders and not any(n.in_minority for n in self.c.nodes.values()):
            self.rejoin_time_s = now - self.heal_t
            self.single_leader_after_heal = True

    def _probe_authority(self) -> None:
        if self.partition_start is not None and self.partition_end is None and self.minority_exclusive_denied is None:
            if self.c.clock.now() - self.partition_start > self.c.nodes[self.c.ids[0]].cfg.neighbor_timeout_s + 4:
                minority = [n for n in self.c.nodes.values() if n.in_minority]
                major = [n for n in self.c.nodes.values() if not n.in_minority and self.c.net.node_up[n.id]]
                if minority and major:
                    self.minority_exclusive_denied = all(not n.can_exercise("EXCLUSIVE")[0] for n in minority)
                    self.majority_exclusive_allowed = any(n.can_exercise("EXCLUSIVE")[0] for n in major)

    def _finalize(self) -> None:
        if self.single_leader_after_heal is None:
            self.single_leader_after_heal = False
        for n in self.c.nodes.values():
            if n.autonomy.mode == "AUTONOMOUS":
                ok, _ = n.autonomy.authorize("fire_thruster_burn", self.c.clock.now())
                if ok:
                    self.unauthorized_allowed += 1

    def _evaluate(self, m: Dict[str, Any]) -> Dict[str, Any]:
        results: List[Dict[str, Any]] = []
        for ch in self.spec["checks"]:
            val = m.get(ch["metric"])
            ok = val is not None and OPS[ch["op"]](val, ch["value"])
            results.append({**ch, "observed": val, "pass": bool(ok)})
        return {"scenario": self.spec["name"], "description": self.spec.get("description", ""),
                "requirements": self.spec["requirements"], "seed": self.seed, "config_hash": config_hash(self.spec),
                "sim_time_s": round(self.c.clock.now(), 3), "metrics": m, "checks": results,
                "passed": all(r["pass"] for r in results),
                "requirements_in_log": sorted(x for x in self.c.log.requirements_covered() if x)}


def run_scenario(name_or_path: str, seed: Optional[int] = None, keep_runner: bool = False):
    r = ScenarioRunner(load_scenario(name_or_path), seed)
    res = r.run()
    return (res, r) if keep_runner else res
