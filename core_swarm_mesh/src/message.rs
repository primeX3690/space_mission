//! Versioned message envelope. `signing_bytes` MUST equal the Python reference byte for byte.
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};

/// Wire envelope (see shared/protocol/message_envelope.md).
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Envelope {
    /// Protocol version.
    pub version: u32,
    /// Message type (HELLO, DATA, ...).
    pub mtype: String,
    /// Sender id.
    pub src: String,
    /// Destination id or "*".
    pub dst: String,
    /// Globally unique id.
    pub msg_id: String,
    /// Sender-monotonic counter.
    pub counter: u64,
    /// Send time (s).
    pub t_sent: f64,
    /// Time to live (s).
    pub ttl_s: f64,
    /// Priority class name.
    pub priority: String,
    /// Hop count (NOT authenticated).
    pub hops: u32,
    /// Application payload (authenticated).
    pub payload: Value,
    /// Crypto profile id.
    pub profile: String,
    /// Hex authentication tag.
    #[serde(default)]
    pub tag: String,
}

impl Envelope {
    /// Canonical bytes covered by the tag: sorted keys, no whitespace, `tag`/`hops`/`via` excluded.
    /// serde_json's default map is a BTreeMap, so object keys are emitted sorted.
    pub fn signing_bytes(&self) -> Vec<u8> {
        let v = json!({
            "version": self.version, "mtype": self.mtype, "src": self.src, "dst": self.dst, "msg_id": self.msg_id,
            "counter": self.counter, "t_sent": self.t_sent, "ttl_s": self.ttl_s, "priority": self.priority,
            "payload": self.payload, "profile": self.profile,
        });
        serde_json::to_vec(&v).expect("serialisable")
    }

    /// True once `now` is past `t_sent + ttl_s`.
    pub fn expired(&self, now: f64) -> bool {
        now > self.t_sent + self.ttl_s
    }
}
