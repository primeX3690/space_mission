# mission_management

Mission policy and task decisions **above** `space_grid_os` (which enforces resource limits) and **below** the ground
segment. Nothing here bypasses admission control: it proposes, `space_grid_os` disposes.

| Module | Purpose | Requirements |
|---|---|---|
| `task_model.py` | Task dataclass (priority, resources, deps, payload needs) | SG-03 |
| `priority_policy.py` | Load/validate priority-class policy from `configs/resource_policy.yaml` | SG-03 |
| `mission_state.py` | Versioned (HLC) mission registers with deterministic merge | ZG-10 |
| `task_scheduler.py` | Dependency-ordered batch submission | SG-09, SG-13 |
| `distributed_task_allocation.py` | Leaderless deterministic allocation (same inputs -> same plan) | ZG-09, ZG-12 |
| `payload_task_migration.py` | Capability/geometry/comms/resource checks before moving a payload task | SG-08 |
| `mission_replanning.py` | Re-plan around lost nodes/capabilities | SG-13 |
| `ground_independent_policy.py` | Build + authenticate the autonomy policy bundle | ZG-01, ZG-13 |
| `degraded_mode_policy.py` | Degradation level -> allowed classes | SG-14 |
| `safe_recovery_policy.py` | Exit criteria for SAFE mode | SG-15, ZG-14 |
