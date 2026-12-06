# Validation plan
1. Unit/property tests (`tests/unit`): algorithms in isolation (routing, store, merge laws, crypto, budgets, breakers).
2. Integration (`tests/integration`, `tests/fault_injection`): multi-node behaviour incl. regression tests for bugs found.
3. Physics (`tests/physics`, `physics_orbital_engine/tests/selftest.cpp`, `flight_hal/tests`): analytic references.
4. Security (`tests/security`): update path, replay/forgery/revocation (scenario), policy default-deny.
5. End to end (`tests/end_to_end`): all 14 scenarios pass; determinism; requirement traceability (36/36 linked).
6. Conformance: `python tools/gen_test_vectors.py --check`, then `cargo test --locked` on a machine with Rust.
7. Campaigns: `python tools/run_fault_campaign.py --scenarios <names> --seeds 10` for seed sensitivity.
Traceability proves linkage, not sufficiency. Sufficiency needs independent review, hardware-in-the-loop and real radio/thermal/power data.
