"""SG-12 / SG-20: protected Space Grid OS versus blind failover as the number of failed nodes grows."""
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from mesh_ref.clock import SimClock  # noqa: E402
from mesh_ref.eventlog import EventLog  # noqa: E402
from mission_management.task_model import RUNNING, Task  # noqa: E402
from sim_orchestrator.resource_bridge import NaiveFailover  # noqa: E402
from space_grid_os.system import build_grid, make_states  # noqa: E402

PRIOS = ["CRITICAL"] * 4 + ["HIGH"] * 6 + ["NORMAL"] * 10 + ["DEFERRABLE"] * 10


def tasks():
    return [Task(f"T{i:02d}", p, duration_s=1e6, cpu=0.9, power_w=2, heat_w=1) for i, p in enumerate(PRIOS)]


def protected(k):
    clk = SimClock(0); log = EventLog(clk)
    g = build_grid(log, make_states(10, cpu_total=4.0, solar_w=500, battery_wh=100, base_load_w=5))
    for t in tasks():
        g.scheduler.submit(t, 0); g.scheduler.place(t, 0)
    for n in [f"S{i:02d}" for i in range(k)]:
        g.recovery.on_fault(n, 100.0, "FAILED", 0.95)
    g.recovery.tick(161.0)
    util = max(sum(a.cpu for a in g.registry.allocs(n)) / 4.0 for n in g.registry.state)
    crit = sum(1 for t in g.scheduler.tasks.values() if t.priority == "CRITICAL" and t.state == RUNNING)
    return {"nodes_alive": 10 - k, "tasks_running": g.scheduler.by_state().get(RUNNING, 0), "critical_running": crit,
            "max_util": round(util, 3), "secondary_node_crashes": 0}


def naive(k):
    nf = NaiveFailover(10, 4.0)
    nf.place_initial(tasks())
    for i in range(k):
        nf.fail(f"N{i:02d}")
    nf.settle()
    crit = sum(1 for t in tasks() if t.priority == "CRITICAL" and nf.owner.get(t.task_id) in nf.alive)
    return {"nodes_alive": len(nf.alive), "tasks_running": nf.running_tasks(), "critical_running": crit,
            "max_util": round(max([nf.load(n) / 4.0 for n in nf.alive] or [0]), 3), "secondary_node_crashes": len(nf.crashed_order) - k}


def main():
    rows = [{"initial_failures": k, "protected": protected(k), "blind_failover": naive(k)} for k in range(1, 7)]
    out = os.path.join(os.path.dirname(__file__), "..", "reports")
    os.makedirs(out, exist_ok=True)
    json.dump(rows, open(os.path.join(out, "bench_cascade_protection.json"), "w"), indent=2)
    print(f"{'fail':>4} | {'protected: run/crit/maxU':>26} | {'blind: alive/run/crit/crashed':>32}")
    for r in rows:
        p, b = r["protected"], r["blind_failover"]
        print(f"{r['initial_failures']:4d} | {p['tasks_running']:6d}/{p['critical_running']:2d}/{p['max_util']:5.2f}            | "
              f"{b['nodes_alive']:3d}/{b['tasks_running']:3d}/{b['critical_running']:2d}/{b['secondary_node_crashes']:3d}")
    return rows


if __name__ == "__main__":
    main()
