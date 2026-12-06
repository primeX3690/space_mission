# Cascade protection (SG-11, SG-12, SG-14)

* Failure impact analysis: affected tasks, transitive dependants, displaced CPU vs surviving headroom ⇒ LOW/ELEVATED/HIGH risk.
* Cascade guard: NORMAL → GUARDED (≥2 failures/120 s or ELEVATED) → TRIPPED (≥4 or HIGH); TRIPPED freezes automatic migration of
  anything but CRITICAL and decays after a quiet period.
* Per-task circuit breakers with bounded attempts, exponential backoff and a system-wide retry budget.
* Containment: token-bucket rate limit per source, isolation on repeated violations.
* Safe degradation: SHED_DEFERRABLE → SHED_NORMAL → MIN_SAFE with hysteresis; CRITICAL is never shed.
* Staged rejoin: PROBATION → 25% → 50% → ACTIVE with health + state-digest checks and rollback.
Measured (benchmarks/bench_cascade_protection.py, 10 nodes, 67% load): with 3 simultaneous failures blind failover collapses to
0 surviving nodes; the protected system keeps 24/30 tasks including all 4 CRITICAL and never exceeds 100% CPU on any node.
