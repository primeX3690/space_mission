# Threat model (working document)

Scope: ISL mesh, ground command path, resource-management plane, configuration updates. Not covered: physical attacks,
RF-layer jamming/spoofing, supply-chain compromise of the build toolchain, side channels.

| ID | Threat | Mitigation in this repo | Residual risk / limitation |
|---|---|---|---|
| T1 | Forged message injection | MAC tag over all signed fields; unknown/forged sender rejected; failed-auth quarantine (SG-17) | Symmetric MAC: any holder of a node's derived key can forge *as that node*; per-node keys limit blast radius to one identity |
| T2 | Replay of captured frames | Per-sender counter window (HELLO), message-id cache + expiry (routed/flooded data), strict single-use for ground commands | DATA may legitimately revisit a node (store-carry-forward, transient loops); bounded to 3 revisits, destination de-duplicates, so a replayed DATA frame can cause bounded extra forwarding but never double delivery |
| T3 | Stale authority | Every lease/command/LSA has expiry; fencing tokens on exclusive resources | Clock skew assumed small relative to TTLs; no secure time source modelled |
| T4 | Compromised/revoked node | Key revocation, quarantine, containment (SG-11), staged rejoin (SG-15) | Revocation propagation is only as fast as the mesh; no distributed revocation-list protocol yet |
| T5 | Message storm / resource exhaustion | Token-bucket rate limit, isolation on strikes, store limits with class reserves, link capacity enforcement | Rate limits are static config |
| T6 | Harvest-now-decrypt-later | 256-bit symmetric primitives; end-to-end AES-256-GCM payload encryption; hash-based (PQ) signatures for ground authority; policy requires ML-KEM-768 for key establishment | ML-KEM backend not bundled (fails closed); pair keys derive from the fleet root, so a root-key holder can decrypt; LMS implementation unreviewed |
| T7 | Malicious update / rollback | PQ-signed bundles (verifier holds only a public key), anti-rollback counter, A/B slots, health-gated commit (SG-19) | LMS key is stateful and finite; implementation unreviewed |
| T8 | Split-brain exploitation | Quorum for EXCLUSIVE authority + leases + fencing tokens | A window of up to (neighbour_timeout + flood delay) exists after a cut in which a minority leader still believes it has quorum; fencing bounds the damage |
| T9 | Poisoned policy bundle | Policy signed with the ground PQ key (symmetric seal refused when a public key is configured), expiry and budgets enforced | Same LMS caveats as T7 |
| T10 | Forged ground-presence beacons | Hash-chain beacons anchored in the signed policy; replay/forgery rejected; fail closed without anchor | Chain is finite; ground must re-anchor via a new signed policy |
