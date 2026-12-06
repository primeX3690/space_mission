# ADR 0002: leases + fencing instead of global consensus
Status: accepted. Links are intermittent and partitions are normal, so a global consensus protocol would stall exactly when
autonomy matters. Local safety needs no agreement; coordination uses expiring leases ordered by (term, id); exclusive ownership
requires quorum + lease and is protected by fencing tokens at the resource. Trade-off: a bounded exposure window after a cut
(documented, tested) instead of blocking.
