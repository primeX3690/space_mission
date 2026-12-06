//! Partition-safe decision authority (mirrors mesh_ref.partition_policy).

/// Decision level.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Level {
    /// Local, reversible, within own resources: never needs a vote.
    Local,
    /// Needs a valid coordinator lease inside the component.
    Coordinated,
    /// Shared/exclusive: needs quorum AND a valid lease.
    Exclusive,
}

/// Returns `(allowed, reason)`; reasons match the Python reference strings.
pub fn authority(level: Level, has_quorum: bool, leader: Option<&str>) -> (bool, &'static str) {
    match level {
        Level::Local => (true, "local_decision"),
        Level::Coordinated => {
            if leader.is_some() { (true, "leader_lease_valid") } else { (false, "no_leader_in_component") }
        }
        Level::Exclusive => {
            if !has_quorum {
                (false, "no_quorum")
            } else if leader.is_none() {
                (false, "no_leader")
            } else {
                (true, "quorum_and_lease")
            }
        }
    }
}
