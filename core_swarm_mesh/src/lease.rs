//! Leases, deterministic ordering and quorum (mirrors mesh_ref.leader).
use std::cmp::Ordering;

/// A coordinator lease.
#[derive(Clone, Debug, PartialEq)]
pub struct Lease {
    /// Election term (fencing token).
    pub term: u64,
    /// Leader node id.
    pub leader: String,
    /// Absolute expiry time (s).
    pub expiry: f64,
}

impl Lease {
    /// Total order: higher term wins; within a term the lexicographically SMALLEST id wins.
    pub fn rank_cmp(&self, other: &Lease) -> Ordering {
        self.term.cmp(&other.term).then_with(|| other.leader.cmp(&self.leader))
    }
    /// True if this lease outranks `other`.
    pub fn beats(&self, other: &Lease) -> bool {
        self.rank_cmp(other) == Ordering::Greater
    }
    /// Same (term, leader).
    pub fn same_rank(&self, other: &Lease) -> bool {
        self.term == other.term && self.leader == other.leader
    }
    /// True while `now < expiry`.
    pub fn valid_at(&self, now: f64) -> bool {
        now < self.expiry
    }
}

/// Strict majority of the last committed membership.
pub fn has_quorum(component: usize, committed: usize) -> bool {
    committed > 0 && component * 2 > committed
}
