# flight_hal

Interfaces (`include/hal.hpp`) isolating hardware from mesh/Space Grid OS logic, plus deterministic simulated
implementations with fault injection (`src/simulated_hal.cpp`). Real drivers must implement the same interfaces and pass
the semantics in `tests/hal_selftest.cpp` (rate budgets, bounded errors, status codes). No real hardware driver is
included: that needs the target board and cannot be validated here.
