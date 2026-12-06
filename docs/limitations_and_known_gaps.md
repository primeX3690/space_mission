# Limitations and known gaps (read before relying on any number)

## Closed in this round (with the evidence)
| Gap | What was done | Evidence |
|---|---|---|
| Ground commands / policy / updates authenticated only by a symmetric "SIM-ONLY" tag | Hash-based post-quantum signatures (LMS/LM-OTS, SP 800-208 construction, `security/pq_signature.py`). Satellites hold ONLY the public key; commands, autonomy-policy bundles and update bundles are verified against it; fail closed without a verifier | `tests/security/test_pq_signature.py`, `test_ground_command_signing.py`, `test_secure_update.py`, scenario `replayed_message_attack` (A7/A8) |
| Forged "ground is present" beacons could suppress autonomy | One-way hash-chain beacons (`mesh_ref/beacon_chain.py`): anchor published in the signed policy, each beacon discloses the next preimage | `tests/security/test_beacon_chain.py`, scenario `ground_station_outage` (G5) |
| Mesh payload confidentiality missing | End-to-end AES-256-GCM for DATA payloads, header bound as AAD, forwarders see only ciphertext | `tests/integration/test_reliable_delivery.py::TestEncryption`, scenario `lossy_links_reliable_delivery` |
| No retransmission/ack layer ("loss is visible") | End-to-end ACK + bounded retransmission with exponential backoff, de-duplicated by logical id, gives up (and logs it) at TTL/retry budget | 20% per-hop loss: 0.5 -> >=0.97 delivery; 30%: improved to >=0.85, not 100% |
| Flat link-state flooding overhead | Periodic LSA refresh 5 s -> 15 s (changes are still flooded immediately); optional multipoint relays | idle bytes/node: 3.4 -> 1.8 KB/s (12 nodes), 7.3 -> 3.5 (30), 18.3 -> 8.0 (80); reconvergence unchanged (7.5 s). MPR gives gains only on small/dense topologies (see below) |
| Rust mirror lacked autonomy/split-horizon coverage | Pure `next_mode` shared by Python and Rust; 192 exhaustive transition vectors + split-horizon next-hop vectors | `tests/unit/test_autonomy_modes.py`, `core_swarm_mesh/tests/conformance.rs` (needs `cargo test`) |

## Still open — needs hardware, labs, or external review (planned with incubator / IISc Bangalore)
* **No flight hardware, real radio, real thermal/power data.** Battery floors, thermal limits and all budgets are placeholders; the power/thermal models are lumped and not validated against a spacecraft. Needs thermal-vacuum, battery and EPS test data.
* **Rust crate has never been compiled** in the environment that produced this repo (no toolchain). Run `cargo test --locked`; the Python reference is authoritative. Rust still lacks link-state flooding, failure detector and election code, and there is no Rust↔C++ FFI crate.
* **LMS implementation is unreviewed.** It passes property tests but not the RFC 8554 known-answer vectors (not reproducible offline) and uses a simple serialisation. Replace with a reviewed library or HSM before flight. LMS is *stateful*: reusing an index breaks security (the code refuses and persists write-ahead, but real key storage needs hardware support). Capacity is 2^H signatures (H=6 here).
* **ML-KEM (FIPS 203) key establishment and ML-DSA are policy + fail-closed seams only**: no reviewed PQ KEM library could be installed offline. Without a KEM, per-pair keys derive from the fleet root: payload encryption protects against outsiders and protocol-following forwarders, NOT against a party that holds the root key.
* **Beacon chain is finite** (20 000 beacons ≈ 55 h at one per 10 s); ground must issue a new signed policy with a new anchor before exhaustion. The shared fleet MAC still authenticates hop-level messages (HELLO/LSA/LEASE).
* **No secure time source**; TTLs assume loosely synchronised clocks.
* **Failure detector** cannot separate a dead cluster from a cut-off cluster from local evidence; it reports UNREACHABLE (safe) and relies on leases for safety.
* **A minority leader can believe it has quorum** for ≈ neighbour_timeout + flood delay after a cut; fencing bounds the damage.
* **Scaling**: still flat link-state. MPR relays select all four neighbours on a 4-regular grid (no gain at 30–80 nodes); beyond ~100–150 nodes hierarchical (per-plane) routing is needed. Per-node cost now ~8 KB/s at 80 nodes in this (JSON) encoding.
* **Loss recovery is end-to-end only.** Above ~25% per-hop loss a link-layer ARQ (radio specific) is the right tool.
* **Orbit model**: J2 + optional exponential drag, simplified ECI↔ECEF (GMST only), low-precision Sun; no lunar/third-body, no SRP.
