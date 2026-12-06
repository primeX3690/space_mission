# Failure scenarios (all in `scenarios/`, run by `python tools/run_scenario.py --all`)
baseline_constellation · ground_station_outage · single_link_failure · five_satellite_failures · multi_link_partition ·
partition_and_rejoin · failed_node_rejoin · eclipse_low_power · thermal_budget_exceeded · payload_reassignment ·
compute_resource_exhaustion · cascade_failure_chain · replayed_message_attack · post_quantum_crypto_interop · lossy_links_reliable_delivery (15 scenarios).
Each scenario declares requirements, events, and numeric pass/fail checks; reports (JSON + Markdown + hash-chained event log)
go to `reports/`. Thresholds are properties of the simulation; see validation_plan.md before treating them as requirements.
