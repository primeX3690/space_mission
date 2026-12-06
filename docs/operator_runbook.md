# Operator runbook (Windows PowerShell; Linux/macOS: replace `py` with `python3`)
```powershell
py -m pip install -r requirements.txt
py tools\build_native.py                  # compiles C++ (needs g++/clang++ from MSYS2/MinGW-w64 or MSVC cl), runs C++ self-tests
py -m unittest discover -s tests -t . -p "test_*.py"
py tools\validate_config.py
py tools\run_scenario.py --all            # 14 scenarios -> reports\
py tools\generate_report.py --all         # reports\summary.md (by requirement)
py tools\run_fault_campaign.py --scenarios five_satellite_failures partition_and_rejoin --seeds 10
py benchmarks\bench_cascade_protection.py
py tools\check_traceability.py            # regenerates docs\requirements_traceability.md
py tools\gen_test_vectors.py --check
cd core_swarm_mesh; cargo generate-lockfile; cargo test --locked
```
Reading a failed scenario: open `reports\<name>.md` (checks table), then `reports\<name>.events.jsonl` (hash-chained log; filter
`kind`, `req`, `node`). `EventLog.verify_chain()` detects edits/truncation.
