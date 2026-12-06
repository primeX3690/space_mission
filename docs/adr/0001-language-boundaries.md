# ADR 0001: language boundaries
Status: accepted. Python holds the executable reference and orchestration (fast to review and test); C++ holds numeric physics
behind a stable C ABI (`bridges/cpp_api.hpp`, versioned, error codes, no C++ types across the boundary); Rust holds the
protocol/security core mirror (`#![forbid(unsafe_code)]`). The Python reference is authoritative; Rust must pass conformance
vectors generated from it. Consequence: three toolchains, but each boundary is narrow and tested.
