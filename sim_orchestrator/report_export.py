"""Write JSON + Markdown reports and the hash-chained event log for a scenario run."""
from __future__ import annotations

import json
import os
from typing import Any, Dict


def export(result: Dict[str, Any], runner, outdir: str) -> Dict[str, str]:
    os.makedirs(outdir, exist_ok=True)
    name = result["scenario"]
    paths = {"json": os.path.join(outdir, f"{name}.json"), "md": os.path.join(outdir, f"{name}.md"),
             "log": os.path.join(outdir, f"{name}.events.jsonl")}
    with open(paths["json"], "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, sort_keys=True, default=str)
    runner.c.log.dump_jsonl(paths["log"])
    with open(paths["md"], "w", encoding="utf-8") as f:
        f.write(markdown(result))
    return paths


def markdown(res: Dict[str, Any]) -> str:
    L = [f"# Scenario `{res['scenario']}` — {'PASS' if res['passed'] else 'FAIL'}", "", res.get("description", ""), "",
         f"- Requirements: {', '.join(res['requirements'])}",
         f"- Seed: {res['seed']}  |  Config hash: `{res['config_hash']}`  |  Simulated time: {res['sim_time_s']} s", "",
         "## Checks", "", "| Check | Req | Metric | Rule | Observed | Result |", "|---|---|---|---|---|---|"]
    for c in res["checks"]:
        obs = c["observed"]
        obs = f"{obs:.4g}" if isinstance(obs, float) else obs
        L.append(f"| {c['id']} | {c['req']} | {c['metric']} | {c['op']} {c['value']} | {obs} | {'PASS' if c['pass'] else '**FAIL**'} |")
    L += ["", "## Metrics", "", "| Metric | Value |", "|---|---|"]
    for k, v in sorted(res["metrics"].items()):
        L.append(f"| {k} | {v:.6g} |" if isinstance(v, float) else f"| {k} | {v} |")
    L += ["", "## Honest scope", "",
          "Results describe behaviour of the simulation models under the stated configuration. They are NOT flight-qualification evidence.", ""]
    return "\n".join(L)
