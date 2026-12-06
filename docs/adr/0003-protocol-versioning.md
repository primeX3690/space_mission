# ADR 0003: protocol versioning and conformance vectors
Status: accepted. Envelope `version` + crypto profile ids with `-vN`. Canonical signing bytes are specified in
shared/protocol/message_envelope.md and pinned by shared/test_vectors/conformance.json (generated from Python, checked in CI and by
a unit test). Breaking change ⇒ bump version, regenerate vectors, update Rust.
