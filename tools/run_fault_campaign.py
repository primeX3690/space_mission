"""Repeat scenarios over many seeds to expose flaky/seed-dependent behaviour (ZG-16, SG-20).

python tools/run_fault_campaign.py --scenarios five_satellite_failures partition_and_rejoin --seeds 10
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from sim_orchestrator.experiment_runner import ScenarioRunner  # noqa: E402
from sim_orchestrator.scenario_loader import load_scenario  # noqa: E402

KEYS = ["delivery_ratio", "recovery_time_s", "rejoin_time_s", "net_bytes", "fd_false_positive_failed", "fd_false_negative",
        "tasks_running", "max_cpu_utilisation"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", nargs="+", required=True)
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--out", default="reports/campaign")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    summary, any_fail = {}, False
    for name in a.scenarios:
        base = load_scenario(name)["constellation"].get("seed", 1)
        runs = [ScenarioRunner(load_scenario(name), base + 1000 * k).run() for k in range(a.seeds)]
        passed = sum(r["passed"] for r in runs)
        stats = {}
        for key in KEYS:
            vals = [r["metrics"][key] for r in runs if isinstance(r["metrics"].get(key), (int, float)) and r["metrics"].get(key) is not None]
            if vals:
                stats[key] = {"min": min(vals), "mean": statistics.fmean(vals), "max": max(vals)}
        failed_checks = sorted({c["id"] for r in runs for c in r["checks"] if not c["pass"]})
        summary[name] = {"runs": len(runs), "passed": passed, "failed_checks": failed_checks, "stats": stats}
        any_fail |= passed != len(runs)
        print(f"{name:34s} {passed}/{len(runs)} seeds pass  failing checks: {failed_checks or '-'}")
    with open(os.path.join(a.out, "campaign.json"), "w") as f:
        json.dump(summary, f, indent=2, sort_keys=True)
    return 1 if any_fail else 0


if __name__ == "__main__":
    sys.exit(main())
