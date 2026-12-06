# Orbital physics validation (PHYS-01 … PHYS-08)
| Check | Reference | Result (this build) |
|---|---|---|
| Circular LEO period closure | two-body period | 0.016 m after one orbit (RK4, 10 s) |
| Energy / angular momentum | conservation, 5 eccentric orbits, DOPRI45 | 6e-12 / 4e-12 relative drift |
| J2 nodal regression | −1.5 J2 n (Re/p)² cos i | 0.37% error over 10 orbits (analytic is first-order) |
| Eclipse fraction | acos(√(h²+2Rh)/(R+h))/π | 0.3781 vs 0.3779 (500 km, β=0) |
| GMST at J2000 | 280.46061837° | exact to 1e-6° |
| Sun position | equinox/solstice declination | ≤0.3° / ≤0.1° |
| Line of sight | exact grazing geometry | boundary exact to 1 mm |
| Torque-free attitude | |H|, energy conservation | <1e-8 drift |
| Thermal/battery | closed-form equilibrium | within 0.05 K |
Limits: simplified ECI↔ECEF (GMST only), low-precision Sun, no lunar/third-body, no SRP, exponential-atmosphere drag only,
UTC≈UT1. Python (numpy) and C++ are cross-validated against each other in tests/physics.
A real bug found by this process: geodetic conversion returned NaN at the poles (fixed, regression test added).
