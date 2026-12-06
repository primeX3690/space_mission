"""ZG-11, SG-17, SG-18: ground commands need an asymmetric (hash-based PQ) signature, not just the shared fleet key."""
import copy
import unittest
from mesh_ref.autonomy import command_message
from sim_orchestrator.harness import Constellation
from security.pq_signature import LmsExhausted


def applied(n):
    return [x["action"] for x in n.autonomy.applied]


class TestSignedCommands(unittest.TestCase):
    def setUp(self):
        self.c = Constellation(3, 4, seed=31, gateways=["S00"])
        self.c.ground_on = True
        self.c.run(70)

    def test_genuine_signed_command_is_applied_fleet_wide(self):
        self.c.ground_command("S00", "set_downlink_rate"); self.c.run(8)
        self.assertTrue(all("set_downlink_rate" in applied(n) for n in self.c.nodes.values()))

    def test_attacker_with_the_fleet_root_key_cannot_command_satellites(self):
        """mac_only = valid mesh MAC (as if the shared root key leaked) but no ground signature."""
        self.c.ground_command("S00", "root_key_forged_cmd", forge="mac_only"); self.c.run(8)
        self.assertFalse(any("root_key_forged_cmd" in applied(n) + [x["action"] for x in n.autonomy.staged] for n in self.c.nodes.values()))
        self.assertTrue(any(r["data"].get("reason") == "unauthenticated" for r in self.c.log.of_kind("ground.cmd_rejected")))

    def test_command_altered_after_signing_is_rejected(self):
        env = self.c.ground_command("S02", "benign_cmd"); self.c.run(8)
        evil = copy.deepcopy(env); evil.payload["action"] = "evil_cmd"; evil.msg_id = "GROUND:evil"; evil.counter += 50
        evil.payload["gcounter"] = evil.counter
        self.c._ground_auth.sign(evil, self.c.clock.now())                 # fleet MAC is fine; signature no longer matches
        self.c.nodes["S21"].receive(evil, "S01"); self.c.run(3)
        self.assertNotIn("evil_cmd", applied(self.c.nodes["S21"]))

    def test_signature_from_a_different_key_is_rejected(self):
        from security.pq_signature import LmsPrivateKey
        rogue = LmsPrivateKey(b"\x07" * 32, height=6)
        env = self.c.ground_command("S00", "x_cmd", forge="mac_only")
        env.payload["sig"] = rogue.sign(command_message("rogue_cmd", env.counter, env.t_sent, env.ttl_s, [])).hex()
        env.payload["action"] = "rogue_cmd"; env.msg_id = "GROUND:rogue"; env.counter += 70; env.payload["gcounter"] = env.counter
        env.payload["sig"] = rogue.sign(command_message("rogue_cmd", env.counter, env.t_sent, env.ttl_s, [])).hex()
        self.c._ground_auth.sign(env, self.c.clock.now())
        self.c.nodes["S22"].receive(env, "S02"); self.c.run(3)
        self.assertNotIn("rogue_cmd", applied(self.c.nodes["S22"]))

    def test_no_verifier_means_fail_closed_for_commands_but_beacons_still_work(self):
        n = self.c.nodes["S03"]; n.ground_verify = None
        self.c.ground_command("S00", "needs_signature_cmd"); self.c.run(8)
        self.assertNotIn("needs_signature_cmd", applied(n))
        self.assertTrue(applied(self.c.nodes["S12"]).count("needs_signature_cmd") == 1)    # others (with verifier) did apply
        self.assertFalse(n.ground.lost(self.c.clock.now()))                                 # beacons unaffected

    def test_signing_key_exhaustion_is_loud_not_silent(self):
        c = Constellation(2, 3, seed=32, gateways=["S00"], ground_key_height=2)
        c.ground_on = True; c.run(70)
        for i in range(3):                                   # policy used index 0 at construction; 3 more fit in H=2
            c.ground_command("S00", f"cmd{i}")
        with self.assertRaises(LmsExhausted):
            c.ground_command("S00", "one_too_many")


if __name__ == "__main__":
    unittest.main()
