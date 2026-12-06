//! Deterministic Dijkstra over a link-state graph; mirrors mesh_ref.routing.shortest_path.
use std::cmp::Ordering;
use std::collections::{BTreeMap, BTreeSet, BinaryHeap};

/// node -> (neighbour -> cost). BTreeMap keeps iteration order deterministic (sorted).
pub type Graph = BTreeMap<String, BTreeMap<String, f64>>;

#[derive(PartialEq)]
struct Item {
    cost: f64,
    node: String,
}
impl Eq for Item {}
impl Ord for Item {
    // BinaryHeap is a max-heap: invert so the SMALLEST (cost, node) pops first, like Python's heapq on (d, node).
    fn cmp(&self, other: &Self) -> Ordering {
        other.cost.total_cmp(&self.cost).then_with(|| other.node.cmp(&self.node))
    }
}
impl PartialOrd for Item {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}

/// Cheapest path src->dst as `(cost, path)`, or `None` if unreachable / unknown nodes.
pub fn shortest_path(g: &Graph, src: &str, dst: &str) -> Option<(f64, Vec<String>)> {
    if !g.contains_key(src) || !g.contains_key(dst) {
        return None;
    }
    let mut dist: BTreeMap<String, f64> = BTreeMap::new();
    let mut prev: BTreeMap<String, String> = BTreeMap::new();
    let mut done: BTreeSet<String> = BTreeSet::new();
    dist.insert(src.to_string(), 0.0);
    let mut pq = BinaryHeap::new();
    pq.push(Item { cost: 0.0, node: src.to_string() });
    while let Some(Item { cost, node }) = pq.pop() {
        if done.contains(&node) {
            continue;
        }
        done.insert(node.clone());
        if node == dst {
            break;
        }
        if let Some(nbrs) = g.get(&node) {
            for (v, w) in nbrs {
                let nd = cost + *w;
                let cur = dist.get(v).copied().unwrap_or(f64::INFINITY);
                if nd < cur - 1e-12 {
                    dist.insert(v.clone(), nd);
                    prev.insert(v.clone(), node.clone());
                    pq.push(Item { cost: nd, node: v.clone() });
                }
            }
        }
    }
    let total = *dist.get(dst)?;
    let mut path = vec![dst.to_string()];
    while path.last().map(|s| s.as_str()) != Some(src) {
        let p = prev.get(path.last().unwrap())?.clone();
        path.push(p);
    }
    path.reverse();
    Some((total, path))
}

/// First hop towards `dst`, optionally avoiding `avoid` as the first hop (split horizon).
pub fn next_hop(g: &Graph, src: &str, dst: &str, avoid: Option<&str>) -> Option<String> {
    let mut gg = g.clone();
    if let Some(a) = avoid {
        if let Some(m) = gg.get_mut(src) {
            m.remove(a);
        }
    }
    let (_, p) = shortest_path(&gg, src, dst)?;
    if p.len() < 2 { None } else { Some(p[1].clone()) }
}
