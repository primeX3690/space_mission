# Partition handling and rejoin (ZG-08, ZG-09, ZG-10)

* Each node computes its component from its **local** link-state database (bidirectional-edge check, LSA freshness).
* Quorum = strict majority of the last committed membership. Two halves can never both have quorum (tested exhaustively).
* Decision levels: LOCAL always; COORDINATED needs a lease in my component; EXCLUSIVE needs quorum and a lease.
* Data keeps flowing inside each component; traffic across the cut is stored (priority classes, reserves, TTL) and released
  after heal. Expired data is dropped, never resurrected. No cross-cut delivery is ever claimed.
* On heal: leases are ordered by (term, lowest id); the stale leader steps down; ownership merges by fencing token;
  registers merge by HLC; event logs merge as a union. All merges are commutative/associative/idempotent (tested).
* Bounded exposure: after a cut, a minority leader can believe it has quorum for at most `neighbor_timeout + flood delay`
  (≈10 s here). Fencing tokens protect exclusive resources in that window (tested).
* Failure vs unreachable (SG-10): `FAILED` is declared only if every last-known neighbour of X is reachable and no longer
  lists X; otherwise `UNREACHABLE`. A silent cluster cannot be classified from local evidence, so safety never depends on it.
Measured (scenario `partition_and_rejoin`): 100% of buffered CRITICAL data delivered after heal, single leader after ~3 s.

Reliable delivery (new): `send_data(..., reliable=True)` adds an end-to-end ACK and bounded retransmission (backoff 6 s doubling, cap 60 s,
6 tries). A buffered copy is never duplicated by a retry; the destination de-duplicates by logical id and re-ACKs. At 20% per-hop loss
delivery of HIGH traffic rises from about 0.5 to >=0.97; at 30% to >=0.85. No guarantee is claimed: after TTL/retry budget the sender gives
up and logs `data.reliable_giveup`.
Routing change: link-state refresh is every 15 s (max age 46 s) while topology changes are flooded immediately, so reconvergence stays 7.5 s
and idle control traffic drops 2.2x (see benchmarks/bench_mesh_overhead.py).
