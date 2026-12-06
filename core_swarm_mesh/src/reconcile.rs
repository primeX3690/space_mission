//! Deterministic merge rules (mirrors mesh_ref.reconcile): LWW registers and fenced ownership.
use serde_json::Value;
use std::cmp::Ordering;
use std::collections::BTreeMap;

/// Hybrid logical clock stamp: (wall time, counter, node id).
#[derive(Clone, Debug, PartialEq)]
pub struct Hlc(pub f64, pub i64, pub String);

impl Hlc {
    /// Total order (wall, counter, node).
    pub fn cmp_hlc(&self, o: &Hlc) -> Ordering {
        self.0.total_cmp(&o.0).then(self.1.cmp(&o.1)).then_with(|| self.2.cmp(&o.2))
    }
}

/// LWW value.
#[derive(Clone, Debug, PartialEq)]
pub struct Versioned {
    /// Stored value.
    pub value: Value,
    /// Version stamp.
    pub hlc: Hlc,
}

/// Fenced exclusive owner.
#[derive(Clone, Debug, PartialEq)]
pub struct Fenced {
    /// Owner node.
    pub owner: String,
    /// Fencing token (monotonic).
    pub token: u64,
    /// Version stamp.
    pub hlc: Hlc,
}

/// Merge b into a copy of a. Highest HLC wins.
pub fn merge_lww(a: &BTreeMap<String, Versioned>, b: &BTreeMap<String, Versioned>) -> BTreeMap<String, Versioned> {
    let mut out = a.clone();
    for (k, vb) in b {
        let replace = match out.get(k) {
            None => true,
            Some(va) => va != vb && vb.hlc.cmp_hlc(&va.hlc) == Ordering::Greater,
        };
        if replace {
            out.insert(k.clone(), vb.clone());
        }
    }
    out
}

/// Merge fenced ownership: higher token wins, then HLC.
pub fn merge_fenced(a: &BTreeMap<String, Fenced>, b: &BTreeMap<String, Fenced>) -> BTreeMap<String, Fenced> {
    let mut out = a.clone();
    for (k, fb) in b {
        let replace = match out.get(k) {
            None => true,
            Some(fa) => fa != fb && fb.token.cmp(&fa.token).then_with(|| fb.hlc.cmp_hlc(&fa.hlc)) == Ordering::Greater,
        };
        if replace {
            out.insert(k.clone(), fb.clone());
        }
    }
    out
}
