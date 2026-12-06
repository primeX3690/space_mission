# Temporary coordinator, leases and fencing (ZG-12, SG-16)

* Lease = (term, leader, expiry). Order: higher term wins; within a term the lexicographically smallest node id wins.
* Claim rules: no valid lease + startup hold passed + lowest eligible rank first (backoff 1.5 s per rank) ⇒ claim term+1.
* Leaders renew every `lease_s/3`; a leader that is no longer eligible relinquishes; a leader seeing a higher lease steps down.
* The mesh runs without a leader (tested): data plane and LOCAL decisions are unaffected; EXCLUSIVE is refused with `no_leader`.
* Task ownership (`space_grid_os.lease_fencing`): tokens increase per resource; a resource refuses lower tokens; reassignment
  of a silent owner's task happens only after its lease expired. Default lease TTL 60 s (configs/resource_policy.yaml).
