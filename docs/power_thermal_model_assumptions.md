# Power/thermal model assumptions
Admission models (`space_grid_os/power_budget.py`, `thermal_budget.py`): lumped, first-order, η=0.95 each way, no battery ageing,
no depth-of-discharge limits, no temperature-dependent capacity, no panel pointing loss, ambient and R_th constant. The C++ models
(`physics_orbital_engine`) add radiator balance, conduction network, solar-array temperature/degradation coefficients.
Validated against analytic references only (radiator equilibrium, two-node equilibrium, battery accounting). They are **not**
validated against a real spacecraft: replace defaults with analysis/test data before any non-simulation use.
