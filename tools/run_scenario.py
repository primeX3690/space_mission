"""python tools/run_scenario.py <name|--all> [--seed N] [--out reports]"""
from __future__ import annotations

import argparse
import glob
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from sim_orchestrator.config import ROOT  # noqa: E402
from sim_orchestrator.experiment_runner import ScenarioRunner  # noqa: E402
from sim_orchestrator.report_export import export  # noqa: E402
from sim_orchestrator.scenario_loader import load_scenario  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario", nargs="?")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--out", default="reports")
    a = ap.parse_args(argv)
    names = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(ROOT, "scenarios", "*.yaml"))) if a.all else [a.scenario]
    bad = 0
    for n in names:
        r = ScenarioRunner(load_scenario(n), a.seed)
        res = r.run()
        export(res, r, a.out)
        print(f"{'PASS' if res['passed'] else 'FAIL'}  {n:34s} checks {sum(c['pass'] for c in res['checks'])}/{len(res['checks'])}")
        bad += 0 if res["passed"] else 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
