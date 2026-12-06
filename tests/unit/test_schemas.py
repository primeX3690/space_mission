"""Shared schemas validate real objects produced by the code, and reject broken ones."""
import copy
import dataclasses
import glob
import json
import os
import unittest
import yaml
from mesh_ref.clock import SimClock
from mesh_ref.eventlog import EventLog
from mission_management.task_model import Task
from sim_orchestrator.config import ROOT
from space_grid_os.resource_state import ResourceState
from tools.schema_check import validate


def schema(name):
    return json.load(open(os.path.join(ROOT, "shared", "schemas", name)))


class TestSchemas(unittest.TestCase):
    def test_envelope_valid_and_invalid(self):
        from tests.unit.test_crypto_policy import mk, env
        _, _, a, _ = mk()
        d = dataclasses.asdict(a.sign(env(), 1.0))
        self.assertEqual(validate(d, schema("message_envelope.schema.json")), [])
        bad = copy.deepcopy(d); bad["priority"] = "URGENT"; del bad["tag"]; bad["counter"] = -1
        self.assertEqual(len(validate(bad, schema("message_envelope.schema.json"))), 3)
        bad2 = copy.deepcopy(d); bad2["rogue"] = 1
        self.assertTrue(validate(bad2, schema("message_envelope.schema.json")))

    def test_task_and_resource_state(self):
        t = dataclasses.asdict(Task("t1", "HIGH", payload_caps={"sar"}))
        t["payload_caps"] = sorted(t["payload_caps"]); t["permissions"] = sorted(t["permissions"])
        self.assertEqual(validate(t, schema("mission_task.schema.json")), [])
        t["priority"] = "MEH"; self.assertTrue(validate(t, schema("mission_task.schema.json")))
        rs = dataclasses.asdict(ResourceState(node="S00"))
        props = schema("resource_state.schema.json")["properties"]
        self.assertEqual(validate({k: v for k, v in rs.items() if k in props}, schema("resource_state.schema.json")), [])

    def test_event_log_records_and_scenarios(self):
        log = EventLog(SimClock(0)); log.emit("x.y", "ZG-01", node="n", a=1)
        for r in log.records:
            self.assertEqual(validate(r, schema("event_log_record.schema.json")), [])
        for p in glob.glob(os.path.join(ROOT, "scenarios", "*.yaml")):
            self.assertEqual(validate(yaml.safe_load(open(p)), schema("scenario.schema.json")), [], p)

    def test_conformance_vectors_are_current(self):
        from tools.gen_test_vectors import OUT, vectors
        text = json.dumps(vectors(), indent=1, sort_keys=True) + "\n"
        self.assertEqual(open(os.path.join(OUT, "conformance.json")).read(), text)


if __name__ == "__main__":
    unittest.main()
