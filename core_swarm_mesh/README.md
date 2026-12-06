# core_swarm_mesh (Rust)

Memory-safe core (`#![forbid(unsafe_code)]`) of the mesh. **Status: written to mirror `mesh_ref` and the conformance
vectors, but NOT compiled or run in the environment that produced this repository (no Rust toolchain was available).**
Treat it as unverified until you run, on your machine:

```powershell
cd core_swarm_mesh
cargo generate-lockfile        # first time only; commit Cargo.lock
cargo test --locked            # conformance.rs must reproduce every vector from the Python reference
cargo clippy -- -D warnings
```

If a conformance test fails, the Python reference (executable spec, fully tested) is authoritative: fix the Rust.
Regenerate vectors with `python tools/gen_test_vectors.py` after any intentional protocol change and bump the protocol
version (docs/adr/0003-protocol-versioning.md).

Implemented: envelope + canonical signing bytes, HMAC-SHA3-256 / HMAC-SHA2-256 profiles with default-deny policy, HKDF key
derivation, sliding replay window, deterministic Dijkstra with split horizon, store-carry-forward, lease ordering / quorum /
authority table, LWW + fenced merge, autonomy mode transition function.
NOT implemented in Rust yet: link-state flooding, neighbour table, failure detector, leader election state machine, async
transport. Those exist (and are tested) only in the Python reference.
PQ asymmetric profiles (ML-KEM/ML-DSA/SLH-DSA) are intentionally absent: wire a reviewed library behind the same profile ids;
until then those code paths must fail closed.
