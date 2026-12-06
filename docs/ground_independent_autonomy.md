# Ground-independent autonomy (ZG-01, ZG-02, ZG-11, ZG-13, ZG-14)

Modes: `NOMINAL → AUTONOMOUS → SAFE`, `AUTONOMOUS/SAFE → HANDOVER → NOMINAL`.
* Ground presence = a fresh authenticated beacon (flooded by gateway nodes). No beacon for `ground_timeout_s` ⇒ AUTONOMOUS.
* AUTONOMOUS allows only actions in the sealed policy bundle (`configs/autonomy_policy.yaml`), within per-action budgets and
  `max_autonomous_s`. Policy expiry, budget exhaustion or a critical fault ⇒ SAFE (minimum safe set only).
* The bundle's tag is verified at load; a modified bundle is refused (tested).
* On ground return the node enters HANDOVER: commands are staged; each is applied only if authentic, unexpired, newer than the
  last applied counter and not in conflict with an active safe operation (deferred otherwise). No abrupt override.
* Every allow/deny/mode change is an event-log record tagged with the requirement.
Authentication (closed in the latest round):
* Autonomy policy bundles and ground commands carry a hash-based post-quantum signature; satellites hold only the public key, so a
  compromised satellite or a leaked fleet root key cannot forge them (tested: MAC-valid forged command is rejected).
* Ground-presence beacons prove knowledge of a hash-chain seed whose anchor is inside the signed policy; forged or replayed beacons
  cannot keep the fleet NOMINAL after ground is lost (tested, scenario `ground_station_outage`).
* Without a configured verifier/anchor a node fails closed (refuses commands, ignores beacons).
Limitations: the beacon chain and the LMS key are finite (see limitations_and_known_gaps.md); hop-level control traffic is still protected
by the shared fleet MAC.
