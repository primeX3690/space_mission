"""ZG-16 / SG-20: exported event logs verify, and tampering is detected."""
import json
import os
import tempfile
import unittest
from observability.log_verify import verify
from sim_orchestrator.experiment_runner import ScenarioRunner
from sim_orchestrator.report_export import export
from sim_orchestrator.scenario_loader import load_scenario


class TestObservability(unittest.TestCase):
    def test_exported_log_verifies_and_tamper_is_detected(self):
        spec = load_scenario("single_link_failure"); spec["duration_s"] = 15; spec["settle_s"] = 20
        r = ScenarioRunner(spec); res = r.run()
        with tempfile.TemporaryDirectory() as d:
            paths = export(res, r, d)
            self.assertTrue(verify(paths["log"]))
            lines = open(paths["log"]).read().splitlines()
            rec = json.loads(lines[5]); rec["data"]["tampered"] = True; lines[5] = json.dumps(rec, sort_keys=True)
            open(paths["log"], "w").write("\n".join(lines) + "\n")
            self.assertFalse(verify(paths["log"]))
            self.assertTrue(os.path.exists(paths["md"]) and os.path.exists(paths["json"]))


if __name__ == "__main__":
    unittest.main()
