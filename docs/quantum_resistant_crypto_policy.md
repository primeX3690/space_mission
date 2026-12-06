# Quantum-resistant cryptography policy (SG-17, SG-18)

Principles: no home-made primitives where a reviewed one exists; algorithm agility by profile id + version; default deny; fail closed.

| Use | Mechanism | Status in this repo |
|---|---|---|
| Hop-level message authentication | HMAC-SHA3-256 / HMAC-SHA2-256 (profile ids, policy-gated) | implemented, tested (Python, Rust) |
| Key derivation | HKDF-SHA3-256, per-node per-epoch keys, rotation + grace, revocation | implemented, tested |
| **Ground command, policy-bundle and update authentication** | **LMS / LM-OTS hash-based signatures (NIST SP 800-208 construction), SHA-256; verifier holds only a public key** | **implemented (`security/pq_signature.py`), property-tested; NOT KAT-validated, see below** |
| **Ground-presence beacons** | SHA-256 one-way hash chain, anchor in the signed policy | implemented, tested |
| **Payload confidentiality** | AES-256-GCM end-to-end, key = HKDF(root, src, dst, epoch), header as AAD | implemented, tested; key derives from the fleet root |
| Key establishment | ML-KEM-768 (FIPS 203) | policy-approved, needs liboqs; fails closed without it |
| Alternative signatures | ML-DSA-65 (FIPS 204), SLH-DSA (FIPS 205) | policy-approved, need liboqs |

Why hash-based signatures: they are standardised for firmware/command signing, their security depends only on SHA-256, and verification
is cheap (about 4k hashes). Cost: a signature is 1316 bytes at H=6 and the signer is **stateful** (an index must never repeat; the code
advances and persists the counter before returning a signature and refuses when exhausted).
Honest status: from-scratch implementation of a standard; validated by property tests (every leaf verifies, every signature byte is
bound, wrong key/message rejected, state reuse refused), not against the RFC 8554 known-answer tests, and with a simplified
serialisation. Swap in a reviewed implementation behind `sign()/verify()` before flight.
In the sandbox no ML-KEM library could be installed; those tests run only when `liboqs-python` is present (`pip install liboqs-python`,
requires the liboqs C library). Migration path: add a profile id, approve it, deprecate the old one, later forbid it.
