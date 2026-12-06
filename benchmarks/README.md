# Benchmarks (SG-20, ZG-07, SG-12)

* `bench_mesh_overhead.py` : idle control-plane bytes per node and Dijkstra cost vs constellation size.
* `bench_cascade_protection.py` : protected Space Grid OS vs blind failover (the baseline in `sim_orchestrator/resource_bridge.py`).

Both are properties of the simulation models, not of flight hardware. Re-run on your machine; wall-clock numbers depend on the CPU.
