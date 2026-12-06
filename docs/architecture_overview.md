# Architecture overview

```
 ground (signed commands, beacons)                 Python reference = executable specification
        │                                           Rust crate      = memory-safe mirror (conformance-pinned)
 ┌──────▼───────────────────────────── per-satellite ──────────────────────────────┐
 │ mesh_ref.Node                                                                      │
 │  HELLO/neighbours → LSA flood → LSDB → Dijkstra → next hop (split horizon)         │
 │  store-carry-forward · failure detector · lease election · partition authority     │
 │  MessageAuth (crypto-agile MAC, replay, quarantine) · AutonomyController           │
 └──────┬──────────────────────────────────────────────────────────────┬────────────┘
        │ verdicts (FAILED/UNREACHABLE/ALIVE)                           │ HAL (flight_hal)
 ┌──────▼───────────────── space_grid_os ────────────────┐       ┌─────▼──────────────┐
 │ ResourceState(+confidence) → AdmissionController       │       │ interfaces + sim   │
 │ (power/thermal/compute/storage/bandwidth/payload)      │       └────────────────────┘
 │ WorkloadScheduler + leases/fencing + dependencies      │  physics_orbital_engine (C++): orbit, J2, eclipse, LOS,
 │ CascadeProtection · circuit breakers · degradation     │  power/thermal, attitude — C ABI → Python ctypes / Rust FFI
 │ Containment · staged NodeRejoin · RecoveryManager      │
 └─────────────────────────────────────────────────────────┘
 sim_orchestrator: scenarios (YAML) → events → metrics → checks → reports (+ hash-chained event log)
```

Design rules: (1) local safety never waits for ground, leader or quorum; (2) every authority expires; (3) exclusive
ownership needs quorum + lease + fencing token; (4) nothing is admitted without a resource decision that is audited;
(5) no delivery guarantee is claimed, outcomes are counted; (6) no bespoke cryptography; (7) every claim is a test or a
labelled limitation.

Language split: Python is the reference and orchestration layer (`mesh_ref`, `space_grid_os`, `mission_management`,
`sim_orchestrator`); C++ holds numerically heavy physics behind a C ABI; Rust holds the security/protocol core mirror.
See `docs/adr/0001-language-boundaries.md`.
