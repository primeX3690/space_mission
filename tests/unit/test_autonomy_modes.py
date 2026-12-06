"""ZG-01, ZG-02, ZG-13, ZG-14: exhaustive properties of the pure autonomy transition function (also pinned for Rust)."""
import itertools
import unittest
from mesh_ref.autonomy import AUTONOMOUS, HANDOVER, NOMINAL, SAFE, next_mode

MODES = [NOMINAL, AUTONOMOUS, SAFE, HANDOVER]
ALL = list(itertools.product(MODES, [False, True], [False, True], [0.0, 50.0, 200.0], [False, True], [False, True], [False, True]))


class TestNextMode(unittest.TestCase):
    def test_critical_fault_is_always_safe(self):
        for cur, lost, pol, el, crit, st, ops in ALL:
            if crit:
                self.assertEqual(next_mode(cur, lost, pol, el, 100.0, crit, st, ops), SAFE)

    def test_never_jumps_from_autonomous_or_safe_straight_to_nominal(self):
        for cur, lost, pol, el, crit, st, ops in ALL:
            if cur in (AUTONOMOUS, SAFE) and not crit:
                self.assertNotEqual(next_mode(cur, lost, pol, el, 100.0, crit, st, ops), NOMINAL)     # must pass through HANDOVER

    def test_handover_waits_for_staged_commands_and_safe_operations(self):
        self.assertEqual(next_mode(HANDOVER, False, True, 0, 100, False, True, False), HANDOVER)
        self.assertEqual(next_mode(HANDOVER, False, True, 0, 100, False, False, True), HANDOVER)
        self.assertEqual(next_mode(HANDOVER, False, True, 0, 100, False, False, False), NOMINAL)

    def test_autonomy_is_bounded_in_time_and_by_policy_validity(self):
        self.assertEqual(next_mode(AUTONOMOUS, True, True, 99.0, 100.0, False, False, False), AUTONOMOUS)
        self.assertEqual(next_mode(AUTONOMOUS, True, True, 101.0, 100.0, False, False, False), SAFE)
        self.assertEqual(next_mode(AUTONOMOUS, True, False, 1.0, 100.0, False, False, False), SAFE)

    def test_new_episode_starts_with_zero_elapsed_even_if_stale_value_passed(self):
        self.assertEqual(next_mode(NOMINAL, True, True, 10_000.0, 100.0, False, False, False), AUTONOMOUS)
        self.assertEqual(next_mode(HANDOVER, True, True, 10_000.0, 100.0, False, False, False), AUTONOMOUS)
        self.assertEqual(next_mode(NOMINAL, True, False, 0.0, 100.0, False, False, False), SAFE)     # no valid policy: straight to SAFE

    def test_safe_stays_safe_while_ground_is_lost(self):
        for el in (0.0, 50.0, 200.0):
            self.assertEqual(next_mode(SAFE, True, True, el, 100.0, False, False, False), SAFE)

    def test_every_input_yields_a_known_mode(self):
        for cur, lost, pol, el, crit, st, ops in ALL:
            self.assertIn(next_mode(cur, lost, pol, el, 100.0, crit, st, ops), MODES)


if __name__ == "__main__":
    unittest.main()
