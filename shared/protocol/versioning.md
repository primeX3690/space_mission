# Protocol and config versioning
* `version` in every envelope; nodes reject versions below `min_protocol_version` (configs/crypto_policy.yaml).
* A breaking change to `signing_bytes` or semantics bumps `version` and regenerates `shared/test_vectors`.
* Crypto profile ids carry their own `-vN` suffix; migration = add the new profile as approved, deprecate the old, later forbid it.
* C ABI (`bridges/abi_version.hpp`): MAJOR must match at load; MINOR is additive only.
