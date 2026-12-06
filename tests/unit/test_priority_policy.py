"""SG-03: priority classes are configurable, validated and auditable."""
import copy
import os
import unittest
import yaml
from mission_management.priority_policy import load_policy, validate
from sim_orchestrator.config import ROOT
from space_grid_os.task_priority import ORDER, DEFAULT_CLASS_POLICY


class TestPriorityPolicy(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(ROOT, "configs", "resource_policy.yaml")
        self.cfg = yaml.safe_load(open(self.path))

    def test_four_classes_loaded_with_version(self):
        p = load_policy(self.path)
        self.assertEqual(p.version, "rp-1"); self.assertEqual(list(p.classes), ORDER)

    def test_defaults_equal_shipped_config(self):
        self.assertEqual({k: {**v} for k, v in DEFAULT_CLASS_POLICY.items()}, self.cfg["classes"])

    def test_missing_class_or_key_rejected(self):
        bad = copy.deepcopy(self.cfg); del bad["classes"]["HIGH"]
        with self.assertRaises(ValueError): validate(bad)
        bad = copy.deepcopy(self.cfg); del bad["classes"]["NORMAL"]["min_soc"]
        with self.assertRaises(ValueError): validate(bad)

    def test_non_monotone_policy_rejected(self):
        bad = copy.deepcopy(self.cfg); bad["classes"]["HIGH"]["min_soc"] = 0.9
        with self.assertRaises(ValueError): validate(bad)

    def test_critical_cannot_be_sheddable(self):
        bad = copy.deepcopy(self.cfg); bad["classes"]["CRITICAL"]["sheddable"] = True
        with self.assertRaises(ValueError): validate(bad)

    def test_policy_version_is_recorded_in_audit(self):
        from tests.unit.test_power_budget import rig
        from mission_management.task_model import Task
        rs, reg, adm, log = rig(solar_w=500)
        adm.audit.policy_version = "rp-1"
        adm.evaluate(Task("x", "NORMAL"), "N", 0.0)
        self.assertEqual(log.of_kind("audit.admission")[-1]["data"]["policy"], "rp-1")


if __name__ == "__main__":
    unittest.main()
