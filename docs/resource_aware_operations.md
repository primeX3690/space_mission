# Resource-aware operations (SG-01 … SG-09)

Admission verdicts: ADMIT / DEFER (transient, with `retry_at`) / REJECT (permanent). All failing reasons are audited.
| Check | Model | Notes |
|---|---|---|
| State freshness | confidence = exp(-age/τ) | stale state defers non-critical work |
| Power | forward SOC projection over eclipse forecast, η=0.95 charge/discharge, 6 h horizon | per-class reserve (CRITICAL 5% … DEFERRABLE 50%), hard floor 2% for everyone |
| Thermal | first-order response, peak = max(T0, T_end) | per-class margin; retry_at from cool-down time |
| Compute/memory/storage | per-class resource fraction (100/95/85/70%) | |
| Bandwidth | strict priority with reserved shares (30/25/20/0%) | |
| Payload | capability + permission + geometry | permanent rejection when missing |
Priority classes are configuration (`configs/resource_policy.yaml`), validated for monotonicity (CRITICAL never sheddable).
All limits are simulation placeholders: flight values need validated analysis (power_thermal_model_assumptions.md).
