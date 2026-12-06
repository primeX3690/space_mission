# ADR 0004: crypto agility and fail-closed PQ
Status: accepted. Profiles are data (configs/crypto_policy.yaml), default deny, classified APPROVED/DEPRECATED/FORBIDDEN. PQ
asymmetric profiles are approved in policy but unavailable without a reviewed backend; the node then refuses those uses instead
of silently downgrading. We do not implement our own signature/KEM schemes.
