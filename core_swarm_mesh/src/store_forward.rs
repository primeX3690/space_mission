//! Bounded store-carry-forward buffer (mirrors mesh_ref.store_forward).
use crate::message::Envelope;

/// Priority rank: CRITICAL=0 .. DEFERRABLE=3 (unknown = NORMAL).
pub fn rank(p: &str) -> u8 {
    match p {
        "CRITICAL" => 0,
        "HIGH" => 1,
        "DEFERRABLE" => 3,
        _ => 2,
    }
}

/// Counters.
#[derive(Default, Debug, Clone)]
pub struct Stats {
    /// Accepted packets.
    pub enqueued: u64,
    /// Released packets.
    pub forwarded: u64,
    /// Expired packets.
    pub expired: u64,
    /// Evicted packets.
    pub evicted: u64,
    /// Rejected because full.
    pub rejected_full: u64,
}

/// Buffer with byte/packet limits, class reserves and expiry.
pub struct Store {
    max_bytes: usize,
    max_packets: usize,
    q: Vec<Envelope>,
    /// Statistics.
    pub stats: Stats,
}

fn size(e: &Envelope) -> usize {
    e.signing_bytes().len() + e.tag.len() / 2 + 8
}

impl Store {
    /// New store; reserves are 25% CRITICAL and 15% HIGH like the reference.
    pub fn new(max_bytes: usize, max_packets: usize) -> Self {
        Self { max_bytes, max_packets, q: Vec::new(), stats: Stats::default() }
    }
    /// Number of queued packets.
    pub fn len(&self) -> usize {
        self.q.len()
    }
    /// True if empty.
    pub fn is_empty(&self) -> bool {
        self.q.is_empty()
    }
    /// Bytes in use.
    pub fn bytes_used(&self) -> usize {
        self.q.iter().map(size).sum()
    }

    /// Drop expired packets; returns how many.
    pub fn purge_expired(&mut self, now: f64) -> usize {
        let before = self.q.len();
        self.q.retain(|e| !e.expired(now));
        let n = before - self.q.len();
        self.stats.expired += n as u64;
        n
    }

    /// Enqueue, evicting the lowest-priority oldest packet that is not of a higher class than the newcomer.
    pub fn enqueue(&mut self, env: Envelope, now: f64) -> bool {
        self.purge_expired(now);
        if env.expired(now) {
            self.stats.expired += 1;
            return false;
        }
        if self.q.iter().any(|e| e.msg_id == env.msg_id) {
            return true;
        }
        let sz = size(&env);
        let r = rank(&env.priority);
        let mut reserved = 0.0;
        if 0 < r { reserved += 0.25; }
        if 1 < r { reserved += 0.15; }
        let usable = (self.max_bytes as f64 * (1.0 - reserved)) as usize;
        while self.bytes_used() + sz > usable || self.q.len() >= self.max_packets {
            let victim = self
                .q
                .iter()
                .enumerate()
                .filter(|(_, e)| rank(&e.priority) >= r)
                .max_by(|(_, a), (_, b)| rank(&a.priority).cmp(&rank(&b.priority)).then(b.t_sent.total_cmp(&a.t_sent)))
                .map(|(i, _)| i);
            match victim {
                None => {
                    self.stats.rejected_full += 1;
                    return false;
                }
                Some(i) => {
                    self.q.remove(i);
                    self.stats.evicted += 1;
                }
            }
        }
        self.q.push(env);
        self.stats.enqueued += 1;
        true
    }

    /// Release packets, highest priority first, for which `send` returns true.
    pub fn drain<F: FnMut(&Envelope) -> bool>(&mut self, now: f64, mut send: F) -> Vec<Envelope> {
        self.purge_expired(now);
        let mut order: Vec<usize> = (0..self.q.len()).collect();
        order.sort_by(|&a, &b| rank(&self.q[a].priority).cmp(&rank(&self.q[b].priority)).then(self.q[a].t_sent.total_cmp(&self.q[b].t_sent)));
        let mut sent_idx = Vec::new();
        for i in order {
            if send(&self.q[i]) {
                sent_idx.push(i);
            }
        }
        sent_idx.sort_unstable_by(|a, b| b.cmp(a));
        let mut out = Vec::new();
        for i in sent_idx {
            out.push(self.q.remove(i));
            self.stats.forwarded += 1;
        }
        out.reverse();
        out
    }
}
