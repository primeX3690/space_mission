"""Run all scenarios and write reports/summary.md (requirement-by-requirement evidence)."""
from __future__ import annotations

import argparse
import glob
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from sim_orchestrator.config import ROOT  # noqa: E402
from sim_orchestrator.experiment_runner import ScenarioRunner  # noqa: E402
from sim_orchestrator.report_export import export  # noqa: E402
from sim_orchestrator.scenario_loader import load_scenario  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--out", default="reports")
    a = ap.parse_args(argv)
    rows, by_req, bad = [], {}, 0
    for p in sorted(glob.glob(os.path.join(ROOT, "scenarios", "*.yaml"))):
        t = time.time()
        r = ScenarioRunner(load_scenario(p))
        res = r.run()
        export(res, r, a.out)
        rows.append((res["scenario"], res["passed"], sum(c["pass"] for c in res["checks"]), len(res["checks"]), time.time() - t))
        bad += 0 if res["passed"] else 1
        for c in res["checks"]:
            by_req.setdefault(c["req"], []).append((res["scenario"], c["id"], c["pass"]))
    L = ["# Scenario summary", "", "| Scenario | Result | Checks | Wall s |", "|---|---|---|---|"]
    L += [f"| {n} | {'PASS' if ok else 'FAIL'} | {p}/{t} | {w:.1f} |" for n, ok, p, t, w in rows]
    L += ["", "## By requirement", "", "| Requirement | Passing checks | Failing checks |", "|---|---|---|"]
    for k in sorted(by_req):
        ok = [x for x in by_req[k] if x[2]]; no = [f"{s}:{i}" for s, i, v in by_req[k] if not v]
        L.append(f"| {k} | {len(ok)} | {', '.join(no) or '-'} |")
    L += ["", "Simulation evidence only; not flight qualification.", ""]
    os.makedirs(a.out, exist_ok=True)
    open(os.path.join(a.out, "summary.md"), "w").write("\n".join(L))
    print("\n".join(L[:4 + len(rows)]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
