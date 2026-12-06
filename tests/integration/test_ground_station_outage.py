"""ZG-01, ZG-02, ZG-11, ZG-13, ZG-14 (Flow A)."""
import unittest
from mesh_ref.autonomy import AUTONOMOUS, HANDOVER, NOMINAL, SAFE
from sim_orchestrator.harness import Constellation, default_autonomy_policy


def make(max_s=3600.0, valid_until=1e9):
    c = Constellation(3, 4, seed=11, gateways=["S00", "S11"], autonomy_valid_until=valid_until, autonomy_max_s=max_s)
    c.ground_on = True
    c.run(70)
    return c


class TestGroundOutage(unittest.TestCase):
    def test_nominal_while_ground_present(self):
        self.assertTrue(all(n.autonomy.mode == NOMINAL for n in make().nodes.values()))

    def test_loss_enters_autonomous_mode_everywhere_and_mesh_keeps_working(self):
        c = make(); c.ground_on = False; c.run(90)
        self.assertTrue(all(n.autonomy.mode == AUTONOMOUS for n in c.nodes.values()), {k: v.autonomy.mode for k, v in c.nodes.items()})
        m = c.nodes["S02"].send_data("S23", {"telemetry": 1}, priority="CRITICAL"); c.run(6)
        self.assertIn(m, c.nodes["S23"].delivered)
        self.assertTrue(c.log.of_kind("autonomy.mode")); self.assertIn("ZG-02", c.log.requirements_covered())

    def test_only_policy_actions_allowed_and_logged(self):
        c = make(); c.ground_on = False; c.run(90)
        a = c.nodes["S03"].autonomy
        ok, why = a.authorize("reroute_traffic", c.clock.now())
        self.assertTrue(ok); self.assertTrue(why.startswith("policy:AP-001"))
        ok, why = a.authorize("fire_thruster_burn", c.clock.now())
        self.assertFalse(ok); self.assertEqual(why, "not_in_policy")
        self.assertTrue(any(r["data"].get("action") == "fire_thruster_burn" for r in c.log.of_kind("autonomy.denied")))

    def test_action_budget_enforced(self):
        c = make(); c.ground_on = False; c.run(90)
        a = c.nodes["S03"].autonomy
        a.policy.action_budget["run_payload_task"] = 3
        self.assertEqual([a.authorize("run_payload_task", c.clock.now())[0] for _ in range(5)], [True, True, True, False, False])

    def test_autonomy_duration_bound_then_safe_mode(self):
        c = make(max_s=120.0); c.ground_on = False; c.run(100)
        self.assertEqual(c.nodes["S01"].autonomy.mode, AUTONOMOUS)
        c.run(150)
        self.assertEqual(c.nodes["S01"].autonomy.mode, SAFE)
        self.assertFalse(c.nodes["S01"].autonomy.authorize("run_payload_task", c.clock.now())[0])
        self.assertTrue(c.nodes["S01"].autonomy.authorize("maintain_attitude", c.clock.now())[0])

    def test_expired_policy_forces_safe_mode(self):
        c = make(valid_until=200.0); c.ground_on = False; c.run(200)
        self.assertEqual(c.nodes["S01"].autonomy.mode, SAFE)

    def test_tampered_policy_bundle_rejected(self):
        c = make()
        pol = c.make_policy(); pol.allowed_actions.add("fire_thruster_burn")          # modified after signing
        self.assertFalse(c.nodes["S01"].autonomy.load_policy(pol))
        self.assertNotIn("fire_thruster_burn", c.nodes["S01"].autonomy.policy.allowed_actions)
        self.assertTrue(c.nodes["S01"].autonomy.load_policy(c.make_policy()))         # a genuine signed bundle is accepted

    def test_symmetric_sealed_policy_refused_when_ground_public_key_configured(self):
        """Anyone holding the shared symmetric key could re-seal a policy; with a ground public key configured the node
        accepts ONLY ground-signed bundles."""
        c = make()
        self.assertFalse(c.nodes["S01"].autonomy.load_policy(default_autonomy_policy()))

    def test_ground_return_is_staged_not_abrupt_override(self):
        c = make(); c.ground_on = False; c.run(90)
        n = c.nodes["S02"]; n.autonomy.active_safe_ops.add("detumble")
        c.ground_on = True; c.run(12)
        self.assertEqual(n.autonomy.mode, HANDOVER)
        c.ground_command("S00", "payload_slew", conflicts_with=["detumble"]); c.ground_command("S00", "set_downlink_rate"); c.run(8)
        applied = [x["action"] for x in n.autonomy.applied]
        self.assertIn("set_downlink_rate", applied); self.assertNotIn("payload_slew", applied)
        self.assertTrue(c.log.of_kind("ground.cmd_deferred"))
        n.autonomy.active_safe_ops.clear(); c.run(5)
        self.assertIn("payload_slew", [x["action"] for x in n.autonomy.applied]); self.assertEqual(n.autonomy.mode, NOMINAL)

    def test_forged_expired_and_replayed_ground_commands_rejected(self):
        c = make(); n = c.nodes["S02"]
        c.ground_command("S00", "forged_cmd", forge=True); c.run(3)
        self.assertNotIn("forged_cmd", [x["action"] for x in n.autonomy.applied + n.autonomy.staged])
        env = c.ground_command("S00", "legit_cmd"); c.run(4)
        self.assertIn("legit_cmd", [x["action"] for x in n.autonomy.applied])
        c.run(30)
        before = len(n.autonomy.applied)
        n.receive(env, "S01")
        self.assertEqual(len(n.autonomy.applied), before)
        reasons = [r["data"]["reason"] for r in c.log.of_kind("security.rejected")]
        self.assertIn("REPLAY", reasons); self.assertIn("BAD_TAG", reasons)


if __name__ == "__main__":
    unittest.main()
