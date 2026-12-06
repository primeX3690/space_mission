# AstroEvo Space Grid OS

Zero-Ground swarm autonomy + quantum-safe, resource-aware Space Grid OS, built from
`AstroEvo_Space_Grid_OS_Mega_Architecture_v2.md` (requirements ZG-01…ZG-16, SG-01…SG-20).

**What this is:** a tested reference implementation and simulation of the mesh, autonomy, partition handling, resource
management and cascade protection logic, with C++ orbital physics, a hardware-abstraction layer, scenarios that produce
requirement-by-requirement evidence, and a Rust core mirror.
**What this is not:** flight software or flight-qualified evidence. Read `docs/limitations_and_known_gaps.md` first.

## Status (verified in the build environment)
| Part | Status |
|---|---|
| Python mesh / autonomy / Space Grid OS / mission mgmt / orchestrator | tested (unit, integration, fault-injection, security, end-to-end) |
| 15 scenarios | all pass; 36/36 requirements linked to tests or scenarios (linkage, not sufficiency) |
| C++ physics engine + C ABI + HAL | compiled with g++ -Wall -Wextra, self-tests pass against analytic references |
| Rust `core_swarm_mesh` | written, **not compiled here** — run `cargo test --locked` (docs/operator_runbook.md) |
| Post-quantum | hash-based LMS signatures protect ground commands, policy bundles, updates; hash-chain beacons; ML-KEM/ML-DSA remain library-dependent seams (not exercised) |
| Payload confidentiality / reliable delivery | AES-256-GCM end-to-end; ACK + bounded retransmission (tested under 20–30% loss) |

## Quick start (Windows PowerShell; Linux/macOS use `python3`)
```powershell
py -m pip install -r requirements.txt
py tools\build_native.py
py -m unittest discover -s tests -t . -p "test_*.py"
py tools\run_scenario.py --all
py tools\generate_report.py --all
```
Linux/macOS with make: `make all && make test-py`.

## Layout
`mesh_ref/` reference mesh · `space_grid_os/` resource/cascade manager · `mission_management/` policy layer ·
`physics_orbital_engine/` C++ physics · `bridges/` C ABI · `flight_hal/` HAL · `core_swarm_mesh/` Rust mirror ·
`sim_orchestrator/` scenarios, metrics, reports · `scenarios/` 14 YAML scenarios · `security/` update path + threat model ·
`shared/` schemas, protocol, conformance vectors · `configs/` · `tools/` · `benchmarks/` · `docs/` (+ ADRs) · `tests/`.

## Headline measured results (simulation)
* 30-node constellation, 5 simultaneous failures: routing reconverges in ≤25 s, 100% delivery, 0 false FAILED verdicts.
* Partition (4|8) then heal: minority denied exclusive authority, buffered CRITICAL data 100% delivered, single leader in ~3 s.
* Control overhead at 80 nodes: 18.3 -> 8.0 KB/s per node with the 15 s refresh profile, reconvergence unchanged (7.5 s).
* 10 nodes at 67% load, 3 simultaneous failures: blind failover collapses to 0 nodes; protected system keeps 24/30 tasks incl. all CRITICAL.
See `docs/` for method and caveats.
