//! Crypto-agile authentication (mirrors mesh_ref.crypto). Only reviewed RustCrypto primitives are used.
//! Asymmetric PQ profiles (ML-KEM / ML-DSA / SLH-DSA) are intentionally NOT implemented here: they must come from a
//! reviewed library behind the same profile ids; until then those uses fail closed.
use crate::message::Envelope;
use hkdf::Hkdf;
use hmac::{Hmac, Mac};
use sha2::Sha256;
use sha3::Sha3_256;
use std::collections::BTreeSet;

/// Outcome of verification.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Verdict {
    /// Accepted.
    Ok,
    /// Tag mismatch or wrong key epoch.
    BadTag,
    /// Expired or future dated.
    Expired,
    /// Unknown sender.
    UnknownSrc,
    /// Profile forbidden or not approved.
    ProfileForbidden,
    /// Profile approved but its backend is unavailable.
    ProfileUnavailable,
}

/// Policy classification of a profile.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Class {
    /// Approved.
    Approved,
    /// Deprecated (still accepted, flagged).
    Deprecated,
    /// Forbidden (default deny).
    Forbidden,
}

/// Loaded policy (from configs/crypto_policy.yaml).
pub struct Policy {
    /// Approved profile ids.
    pub approved: BTreeSet<String>,
    /// Deprecated profile ids.
    pub deprecated: BTreeSet<String>,
    /// Forbidden profile ids.
    pub forbidden: BTreeSet<String>,
}

const KNOWN: [&str; 2] = ["SYM-HMAC-SHA3-256-v1", "SYM-HMAC-SHA2-256-v1"];

impl Policy {
    /// Default deny: unknown or unlisted profiles are forbidden.
    pub fn classify(&self, pid: &str) -> Class {
        if self.forbidden.contains(pid) || !KNOWN.contains(&pid) {
            return Class::Forbidden;
        }
        if self.deprecated.contains(pid) {
            return Class::Deprecated;
        }
        if self.approved.contains(pid) {
            return Class::Approved;
        }
        Class::Forbidden
    }
}

/// HKDF-SHA3-256 (no salt), as `mesh_ref.crypto.hkdf_sha3`.
pub fn hkdf_sha3(root: &[u8], info: &[u8], len: usize) -> Vec<u8> {
    let hk = Hkdf::<Sha3_256>::new(None, root);
    let mut okm = vec![0u8; len];
    hk.expand(info, &mut okm).expect("valid length");
    okm
}

/// Per-node, per-epoch key: `HKDF(root, "astroevo/mesh/v1|node|epoch")`.
pub fn node_key(root: &[u8], node: &str, epoch: u64) -> Vec<u8> {
    hkdf_sha3(root, format!("astroevo/mesh/v1|{}|{}", node, epoch).as_bytes(), 32)
}

/// Hex HMAC tag for a MAC profile; `None` if the profile is not a supported MAC.
pub fn mac_hex(profile: &str, key: &[u8], msg: &[u8]) -> Option<String> {
    match profile {
        "SYM-HMAC-SHA3-256-v1" => {
            let mut m = <Hmac<Sha3_256> as Mac>::new_from_slice(key).ok()?;
            m.update(msg);
            Some(hex::encode(m.finalize().into_bytes()))
        }
        "SYM-HMAC-SHA2-256-v1" => {
            let mut m = <Hmac<Sha256> as Mac>::new_from_slice(key).ok()?;
            m.update(msg);
            Some(hex::encode(m.finalize().into_bytes()))
        }
        _ => None,
    }
}

/// Constant-time-ish hex comparison (length leak only).
fn ct_eq(a: &str, b: &str) -> bool {
    a.len() == b.len() && a.bytes().zip(b.bytes()).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

/// Stateless verification of everything except replay (replay state lives in `replay`).
pub fn verify(env: &Envelope, now: f64, policy: &Policy, known: &BTreeSet<String>, root: &[u8], epoch: u64) -> Verdict {
    if !known.contains(&env.src) {
        return Verdict::UnknownSrc;
    }
    if policy.classify(&env.profile) == Class::Forbidden {
        return Verdict::ProfileForbidden;
    }
    if !KNOWN.contains(&env.profile.as_str()) {
        return Verdict::ProfileUnavailable;
    }
    if env.expired(now) || env.t_sent > now + 5.0 {
        return Verdict::Expired;
    }
    let key = node_key(root, &env.src, epoch);
    match mac_hex(&env.profile, &key, &env.signing_bytes()) {
        Some(t) if ct_eq(&t, &env.tag) => Verdict::Ok,
        _ => Verdict::BadTag,
    }
}
