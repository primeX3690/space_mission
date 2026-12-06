"""Every shipped scenario must pass, and every requirement must have evidence (ZG-16, SG-20)."""
import glob
import os
import unittest
from sim_orchestrator.config import ROOT
from sim_orchestrator.experiment_runner import ScenarioRunner
from sim_orchestrator.scenario_loader import load_scenario

NAMES = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(ROOT, "scenarios", "*.yaml")))


class TestScenarios(unittest.TestCase):
    def test_fifteen_scenarios_shipped(self):
        self.assertEqual(len(NAMES), 15, NAMES)

    def test_each_scenario_passes_and_produces_intact_log(self):
        for n in NAMES:
            with self.subTest(scenario=n):
                r = ScenarioRunner(load_scenario(n)); res = r.run()
                failed = [(c["id"], c["metric"], c["observed"]) for c in res["checks"] if not c["pass"]]
                self.assertEqual(failed, [], n)
                self.assertTrue(r.c.log.verify_chain())

    def test_same_seed_is_deterministic(self):
        a = ScenarioRunner(load_scenario("single_link_failure"), 5).run()["metrics"]
        b = ScenarioRunner(load_scenario("single_link_failure"), 5).run()["metrics"]
        self.assertEqual(a, b)

    def test_traceability_covers_all_requirements(self):
        from tools import check_traceability
        self.assertEqual(check_traceability.main(), 0)


if __name__ == "__main__":
    unittest.main()
