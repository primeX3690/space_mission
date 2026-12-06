# Message envelope (protocol version 1)

Fields: `version, mtype, src, dst, msg_id, counter, t_sent, ttl_s, priority, hops, payload, profile, tag` (+ local-only `via`).

**Authenticated bytes** (`signing_bytes`): UTF-8 JSON object of `version, mtype, src, dst, msg_id, counter, t_sent, ttl_s,
priority, payload, profile`, keys sorted, separators `,` and `:` (no whitespace), ASCII-escaped, floats in shortest
round-trip form. `tag`, `hops` and `via` are excluded: `hops` changes in transit, `via` is a local routing hint. Python
(`mesh_ref/messages.py`) and Rust (`core_swarm_mesh/src/message.rs`) must emit identical bytes; pinned by
`shared/test_vectors/conformance.json`.

**Tag**: `HMAC(key(src, epoch), signing_bytes)` with the hash of the named profile. `payload._ep` carries the key epoch.
Key = `HKDF-SHA3-256(root, info="astroevo/mesh/v1|<node>|<epoch>")`.

**Validity**: reject if `now > t_sent + ttl_s`, `t_sent > now + 5 s`, `version < min_protocol_version`, unknown `src`, profile
not APPROVED/DEPRECATED, tag mismatch, key revoked, sender quarantined, or replay.

**Replay rules**: HELLO uses a per-sender counter window (64). DATA/LSA/LEASE/GROUND_CMD use a message-id cache kept until
expiry; DATA tolerates 3 revisits (store-carry-forward, transient loops), flooded types and ground commands tolerate none.
The destination de-duplicates delivery by `msg_id`.

**Limitations**: symmetric tags authenticate key possession, not non-repudiation. Payload confidentiality is not provided
by the MAC profiles (an AEAD primitive exists but is not wired into the mesh).

**Added in this round**: `mtype ACK` (payload `{rid}`) acknowledges reliable DATA; reliable DATA carries `_rid` (clear) and, with encryption on,
`{_enc: base64(nonce||AES-256-GCM ciphertext), _ek: key epoch}` instead of the plaintext payload; AAD = `src|dst|msg_id`. Ground commands carry
`sig` (hex LMS signature over `{action,gcounter,t_sent,ttl_s,conflicts_with}`); ground beacons carry `bidx`/`belem` (hash-chain proof).
