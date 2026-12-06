# ADR 0005: evidence discipline
Status: accepted. Every requirement links to tests/scenarios (tools/check_traceability.py fails on gaps). Scenario checks are
numeric. Bugs found by tests are kept as regression tests (forwarding-loss under reconvergence, polar NaN, lease renewal of down
nodes, thermal peak when cooling). Anything not verified here is stated in limitations_and_known_gaps.md.
