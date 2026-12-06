"""Versioned message envelope (shared/protocol/message_envelope.md)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from typing import Any, Dict

PROTOCOL_VERSION = 1

HELLO = "HELLO"
HEARTBEAT = "HEARTBEAT"
DATA = "DATA"
GROUND_CMD = "GROUND_CMD"
LEASE = "LEASE"
STATE_SYNC = "STATE_SYNC"
ACK = "ACK"                # end-to-end acknowledgement of reliable DATA

PRIORITIES = {"CRITICAL": 0, "HIGH": 1, "NORMAL": 2, "DEFERRABLE": 3}


@dataclass
class Envelope:
    version: int
    mtype: str
    src: str
    dst: str            # node id or "*" for neighbour broadcast
    msg_id: str
    counter: int        # per-sender monotonically increasing
    t_sent: float
    ttl_s: float        # message expires at t_sent + ttl_s (ZG-11)
    priority: str = "NORMAL"
    hops: int = 0
    payload: Dict[str, Any] = field(default_factory=dict)
    profile: str = "SYM-HMAC-SHA3-256-v1"
    tag: str = ""
    via: str = ""       # previous hop: local routing hint, NOT authenticated, never signed

    def signing_bytes(self) -> bytes:
        d = asdict(self)
        d.pop("tag")
        d.pop("hops")       # mutable in transit
        d.pop("via")
        return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()

    def size_bytes(self) -> int:
        return len(self.signing_bytes()) + len(self.tag) // 2 + 8

    def expired(self, now: float) -> bool:
        return now > self.t_sent + self.ttl_s
