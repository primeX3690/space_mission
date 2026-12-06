"""Metric collection (observability/metric_catalog.md)."""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict

from mission_management.task_model import RUNNING


def collect(r) -> Dict[str, Any]:
    c = r.c
    m: Dict[str, Any] = {}
    sent = {k: v for k, v in r.msgs.items() if v[2] in r.count_priorities}
    ok, delays = 0, []
    by_prio: Dict[str, list] = {}
    for mid, (s, d, p) in sent.items():
        rec = c.nodes[d].delivered.get(mid)
        by_prio.setdefault(p, []).append(1 if rec else 0)
        if rec:
            ok += 1
            delays.append(rec["t"] - c.nodes[s].created[mid])
    m["messages_sent"] = len(sent)
    m["delivery_ratio"] = ok / len(sent) if sent else 1.0
    m["delay_mean_s"] = sum(delays) / len(delays) if delays else 0.0
    m["delay_max_s"] = max(delays) if delays else 0.0
    for p, v in by_prio.items():
        m[f"delivery_ratio_{p}"] = sum(v) / len(v)
    m["store_enqueued"] = sum(n.store.stats.enqueued for n in c.nodes.values())
    m["store_forwarded"] = sum(n.store.stats.forwarded for n in c.nodes.values())
    m["store_expired"] = sum(n.store.stats.expired for n in c.nodes.values())
    m["store_evicted"] = sum(n.store.stats.evicted for n in c.nodes.values())
    m["store_rejected_full"] = sum(n.store.stats.rejected_full for n in c.nodes.values())
    m["store_left_in_queues"] = sum(len(n.store) for n in c.nodes.values())
    m["duplicates_delivered"] = sum(n.stats["dup"] for n in c.nodes.values())
    m["retransmissions"] = sum(n.stats["retx"] for n in c.nodes.values())
    m["acks_received"] = sum(n.stats["acks_rx"] for n in c.nodes.values())
    m["reliable_giveups"] = sum(n.stats["giveups"] for n in c.nodes.values())
    m["reliable_pending"] = sum(len(n.pending) for n in c.nodes.values())
    m["decrypt_failures"] = sum(n.stats["decrypt_fail"] for n in c.nodes.values())
    m["net_tx_msgs"] = c.net.counters["tx"]
    m["net_bytes"] = c.net.counters["bytes"]
    m["net_over_capacity_drops"] = c.net.counters["over_capacity"]
    m["net_lost"] = c.net.counters["lost"]
    m["recovery_time_s"] = r.recovery_time_s
    m["partition_duration_s"] = (r.partition_end - r.partition_start) if r.partition_start is not None and r.partition_end is not None else 0.0
    m["rejoin_time_s"] = r.rejoin_time_s
    m["single_leader_after_heal"] = r.single_leader_after_heal
    m["minority_exclusive_denied"] = r.minority_exclusive_denied
    m["majority_exclusive_allowed"] = r.majority_exclusive_allowed
    m["autonomous_nodes"] = sum(1 for n in c.nodes.values() if n.autonomy.mode == "AUTONOMOUS")
    m["safe_mode_nodes"] = sum(1 for n in c.nodes.values() if n.autonomy.mode == "SAFE")
    m["nominal_nodes"] = sum(1 for n in c.nodes.values() if n.autonomy.mode == "NOMINAL")
    m["unauthorized_actions_allowed"] = r.unauthorized_allowed
    # detection quality (ground truth vs verdicts of every live node)
    fp = fn = tp = 0
    alive = set(r.truth.alive())
    for obs in alive:
        for x, st in c.nodes[obs].verdicts.items():
            if x in alive and st == "FAILED":
                fp += 1
            if x in r.truth.dead and st == "FAILED":
                tp += 1
        for x in r.truth.dead:
            if c.nodes[obs].verdicts.get(x) not in ("FAILED", "UNREACHABLE"):
                fn += 1
    m["fd_false_positive_failed"] = fp
    m["fd_false_negative"] = fn
    m["fd_true_failed"] = tp
    rej = Counter(rec["data"]["reason"] for rec in c.log.of_kind("security.rejected"))
    m["security_rejections"] = sum(rej.values())
    for k, v in rej.items():
        m[f"rejected_{k}"] = v
    m["commands_rejected_unauthenticated"] = sum(1 for x in c.log.of_kind("ground.cmd_rejected") if x["data"].get("reason") == "unauthenticated")
    m["forged_commands_applied"] = sum(1 for n in c.nodes.values() for x in n.autonomy.applied if str(x.get("action", "")).startswith(("forged", "root_key_forged")))
    m["forged_accepted"] = r.forged_accepted()
    m["replays_applied"] = r.replays_applied()
    m["replays_injected"] = r.replays_injected
    m["forgeries_injected"] = r.forgeries_injected
    if r.grid is not None:
        g = r.grid
        st = g.scheduler.by_state()
        m["tasks_total"] = len(g.scheduler.tasks)
        m["tasks_running"] = st.get("RUNNING", 0)
        m["tasks_shed"] = st.get("SHED", 0)
        m["tasks_deferred"] = st.get("DEFERRED", 0)
        m["tasks_rejected"] = st.get("REJECTED", 0)
        m["tasks_migrated"] = g.scheduler.stats.migrated
        m["migration_blocked"] = g.scheduler.stats.migration_blocked
        m["stale_token_rejected"] = g.scheduler.stats.stale_token_rejected
        cap = [sum(a.cpu for a in g.registry.allocs(n)) / g.registry.state[n].cpu_total for n in g.registry.state]
        m["max_cpu_utilisation"] = max(cap) if cap else 0.0
        m["resource_budget_violations"] = sum(1 for u in cap if u > 1.0 + 1e-9)
        m["cascade_state"] = g.cascade.state
        m["cascade_trips"] = g.cascade.trips
        m["degradation_level"] = g.degradation.level
        m["critical_not_lost"] = all(t.state in (RUNNING, "DONE") for t in g.scheduler.tasks.values() if t.priority == "CRITICAL")
        m["min_battery_soc"] = r.min_soc_seen
        m["max_temp_c"] = r.max_temp_seen
        m["thermal_limit_violations"] = r.thermal_violations
        m["soc_floor_violations"] = r.soc_floor_violations
        m["payload_violations"] = sum(1 for t in g.scheduler.tasks.values() if t.state == RUNNING and t.owner
                                      and not (t.payload_caps <= g.registry.state[t.owner].payload_caps
                                               and t.permissions <= g.registry.state[t.owner].permissions))
        m["rejoin_completed"] = len(g.audit.records("rejoin_complete"))
        m["rejoin_rollbacks"] = len(g.audit.records("rejoin_rollback"))
        m["audit_records"] = len(g.audit.records())
        m["admission_rejections"] = sum(1 for x in g.audit.records("admission") if x["data"]["verdict"] == "REJECT")
        m["admission_deferrals"] = sum(1 for x in g.audit.records("admission") if x["data"]["verdict"] == "DEFER")
        m["isolated_nodes"] = len(g.containment.isolated)
        m["nodes_active"] = len(g.registry.nodes(("ACTIVE",)))
        m["nodes_probation"] = len(g.registry.nodes(("PROBATION",)))
        m["nodes_quarantined"] = len(g.registry.nodes(("QUARANTINED",)))
        m["breaker_trips"] = sum(b.trips for b in g.scheduler.breakers._b.values())
    from mesh_ref import crypto as _cr
    m["pq_backend_available"] = 1 if _cr.pq_backend_available() else 0
    m["event_log_records"] = len(c.log.records)
    m["event_log_chain_ok"] = c.log.verify_chain()
    return m
