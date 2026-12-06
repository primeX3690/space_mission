//! Core swarm mesh logic. Behaviour is specified by the Python reference (`mesh_ref`) and pinned by language-neutral
//! vectors in `shared/test_vectors/conformance.json` (see `tests/conformance.rs`).
#![forbid(unsafe_code)]
#![warn(missing_docs)]

pub mod autonomy;
pub mod crypto;
pub mod lease;
pub mod message;
pub mod partition_policy;
pub mod reconcile;
pub mod replay;
pub mod routing;
pub mod store_forward;
