"""Executes scenario events against a Constellation (+ optional GridOS)."""
from __future__ import annotations

import copy
from typing import Any, Dict, List

from mission_management.task_model import Task


class EventInjector:
    def __init__(self, runner):
        self.r = runner
        self.partitions: Dict[str, list] = {}
        self.captured: Dict[str, Any] = {}

    def _first_fault(self, t: float) -> None:
        if self.r.first_fault_t is None:
            self.r.first_fault_t = t

    def apply(self, ev: Dict[str, Any]) -> None:
        r, c = self.r, self.r.c
        act = ev["action"]
        t = c.clock.now()
        if act == "kill_nodes":
            c.kill(*ev["nodes"])
            for n in ev["nodes"]:
                r.truth.killed(n, t)
            self._first_fault(t)
        elif act == "revive_nodes":
            c.revive(*ev["nodes"], cold=ev.get("cold", True))
            for n in ev["nodes"]:
                r.truth.revived(n)
        elif act == "cut_link":
            c.cut(ev["a"], ev["b"])
            r.cut_edges.append((ev["a"], ev["b"]))
            self._first_fault(t)
        elif act == "restore_link":
            c.restore(ev["a"], ev["b"])
        elif act == "partition":
            self.partitions[ev.get("name", "p")] = c.partition(ev["group"])
            r.partition_start = t
            self._first_fault(t)
        elif act == "heal":
            c.heal(self.partitions.pop(ev.get("name", "p")))
            r.partition_end = t
            r.heal_t = t
        elif act == "ground":
            c.ground_on = ev["state"] == "on"
            if not c.ground_on:
                r.ground_off_t = t
        elif act == "ground_cmd":
            env = c.ground_command(ev["via"], ev["cmd"], conflicts_with=ev.get("conflicts_with"),
                                   forge=ev.get("forge", False), ttl=ev.get("ttl", 120.0))   # forge: true | "mac_only"
            if ev.get("capture"):
                self.captured[ev["capture"]] = copy.deepcopy(env)
        elif act == "forge_beacon":
            # attacker holds the fleet root key: valid MAC, but cannot know the hash-chain preimage
            for n in ev["at"]:
                c.ground_command(n, "ground_beacon", forge="bad_beacon")
        elif act == "replay":
            env = copy.deepcopy(self.captured[ev["name"]])
            for n in ev["to"]:
                c.nodes[n].receive(copy.deepcopy(env), ev.get("via", "ATTACKER"))
            r.replays_injected += len(ev["to"])
        elif act == "send":
            for i in range(ev.get("count", 1)):
                mid = c.nodes[ev["src"]].send_data(ev["dst"], {"i": i}, priority=ev.get("priority", "NORMAL"), ttl=ev.get("ttl_s"), reliable=ev.get("reliable", False))
                r.msgs[mid] = (ev["src"], ev["dst"], ev.get("priority", "NORMAL"))
        elif act == "forge_data":
            from mesh_ref.messages import Envelope, DATA, PROTOCOL_VERSION
            for i in range(ev.get("count", 1)):
                e = Envelope(PROTOCOL_VERSION, DATA, ev["as_src"], ev["dst"], f"FORGED:{i}:{t}", 10_000 + i, t, 60.0,
                             "NORMAL", 0, {"evil": 1}, tag="ab" * 32)
                c.nodes[ev["at"]].receive(e, ev.get("via", "ATTACKER"))
                r.forgeries_injected += 1
        elif act == "revoke_key":
            c.keystore.revoke(ev["node"])
        elif act == "set_resource":
            rs = r.grid.registry.state[ev["node"]]
            for k, v in ev["values"].items():
                setattr(rs, k, [tuple(x) for x in v] if k == "eclipses" else v)
            rs.t = t
        elif act == "add_tasks":
            self._tasks(ev, t)
        elif act == "fail_grid_nodes":
            for n in ev["nodes"]:
                r.grid.recovery.on_fault(n, t, "FAILED", 0.95)
                r.truth.killed(n, t)
            self._first_fault(t)
        elif act == "recover_grid_nodes":
            for n in ev["nodes"]:
                r.grid.recovery.on_recovered(n, t)
        elif act == "grid_health_report":
            for n in ev["nodes"]:
                r.grid.rejoin.report(n, t, ev.get("healthy", True), ev.get("digest", "d"), ev.get("expected", "d"))
        else:
            raise ValueError(f"unknown scenario action {act}")

    def _tasks(self, ev: Dict[str, Any], now: float) -> None:
        from mission_management.task_scheduler import submit_batch
        r = self.r
        mix: List[str] = ev.get("mix") or [ev.get("priority", "NORMAL")] * ev.get("count", 1)
        tasks = []
        for i, p in enumerate(mix):
            tasks.append(Task(f"{ev.get('prefix', 'T')}{len(r.grid.scheduler.tasks) + i:03d}", p,
                              duration_s=ev.get("duration_s", 1e6), cpu=ev.get("cpu", 0.9), power_w=ev.get("power_w", 2.0),
                              heat_w=ev.get("heat_w", 1.0), mem_mb=ev.get("mem_mb", 64), storage_mb=ev.get("storage_mb", 16),
                              payload_caps=set(ev.get("payload_caps", [])), permissions=set(ev.get("permissions", [])),
                              depends_on=list(ev.get("depends_on", [])), bw_bps=ev.get("bw_bps", 0.0)))
        submit_batch(r.grid, tasks, now)
