//! Sliding-window anti-replay (RFC 4303 style); mirrors mesh_ref.crypto.ReplayWindow (width <= 64).
use std::collections::HashMap;

/// Per-sender replay window.
pub struct ReplayWindow {
    width: u32,
    highest: HashMap<String, i64>,
    bitmap: HashMap<String, u64>,
}

impl ReplayWindow {
    /// New window; `width` must be in 1..=64.
    pub fn new(width: u32) -> Self {
        assert!((1..=64).contains(&width), "width must be 1..=64");
        Self { width, highest: HashMap::new(), bitmap: HashMap::new() }
    }

    fn mask(&self) -> u64 {
        if self.width >= 64 { u64::MAX } else { (1u64 << self.width) - 1 }
    }

    /// Returns true if `counter` is fresh for `src` and records it.
    pub fn check_and_update(&mut self, src: &str, counter: i64) -> bool {
        let hi = *self.highest.get(src).unwrap_or(&-1);
        let bm = *self.bitmap.get(src).unwrap_or(&0);
        if counter > hi {
            let shift = (counter - hi) as u64;
            let nb = if hi >= 0 {
                let shifted = if shift >= 64 { 0 } else { bm << shift };
                (shifted | 1) & self.mask()
            } else {
                1
            };
            self.highest.insert(src.to_string(), counter);
            self.bitmap.insert(src.to_string(), nb);
            return true;
        }
        let offset = (hi - counter) as u64;
        if offset >= self.width as u64 || bm & (1u64 << offset) != 0 {
            return false;
        }
        self.bitmap.insert(src.to_string(), bm | (1u64 << offset));
        true
    }
}
