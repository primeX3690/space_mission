"""CLI: python -m sim_orchestrator.main_sim <scenario> [--seed N] [--out reports] [--dashboard]"""
from __future__ import annotations

import argparse
import sys

from .experiment_runner import ScenarioRunner
from .report_export import export, markdown
from .scenario_loader import load_scenario
from .telemetry_gui import render_text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--out", default="reports")
    ap.add_argument("--dashboard", action="store_true")
    a = ap.parse_args(argv)
    r = ScenarioRunner(load_scenario(a.scenario), a.seed)
    res = r.run()
    paths = export(res, r, a.out)
    if a.dashboard:
        print(render_text(r.c))
    print(markdown(res).split("## Metrics")[0])
    print("artifacts:", ", ".join(paths.values()))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
