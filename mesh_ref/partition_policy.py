"""Partition-safe decision authority (ZG-08, ZG-09, SG-16).

LOCAL       safe, reversible, own resources: always allowed (subject to the autonomy policy), never needs a vote.
COORDINATED needs a valid coordinator lease inside MY component (allowed in a minority partition).
EXCLUSIVE   changes shared ownership: needs QUORUM of the last committed membership AND a valid lease."""
from __future__ import annotations

from typing import Optional, Tuple

LOCAL, COORDINATED, EXCLUSIVE = "LOCAL", "COORDINATED", "EXCLUSIVE"


def authority(level: str, now: float, has_quorum: bool, leader: Optional[str]) -> Tuple[bool, str]:
    if level == LOCAL:
        return True, "local_decision"
    if level == COORDINATED:
        return (leader is not None), ("leader_lease_valid" if leader else "no_leader_in_component")
    if level == EXCLUSIVE:
        if not has_quorum:
            return False, "no_quorum"
        if leader is None:
            return False, "no_leader"
        return True, "quorum_and_lease"
    raise ValueError(level)
