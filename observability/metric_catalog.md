# Metric catalog (sim_orchestrator/metrics.py)
Data plane: messages_sent, delivery_ratio(+per class), delay_mean_s/max, duplicates_delivered, store_{enqueued,forwarded,expired,evicted,rejected_full,left_in_queues}, net_{tx_msgs,bytes,over_capacity_drops,lost}.
Resilience: recovery_time_s, rejoin_time_s, partition_duration_s, single_leader_after_heal, minority_exclusive_denied, majority_exclusive_allowed, fd_{false_positive_failed,false_negative,true_failed}.
Autonomy/security: autonomous_nodes, safe_mode_nodes, unauthorized_actions_allowed, security_rejections, rejected_<REASON>, forged_accepted, replays_applied.
Resources: tasks_{running,shed,deferred,rejected,migrated}, migration_blocked, stale_token_rejected, max_cpu_utilisation, resource_budget_violations, cascade_{state,trips}, degradation_level, critical_not_lost (RUNNING or DONE), min_battery_soc, max_temp_c, soc_floor_violations, thermal_limit_violations, payload_violations, rejoin_{completed,rollbacks}, admission_{rejections,deferrals}, breaker_trips.
Integrity: event_log_records, event_log_chain_ok, pq_backend_available.
