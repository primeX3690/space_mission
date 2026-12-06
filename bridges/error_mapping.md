# C ABI error codes
| Code | Name | Meaning | Python | Rust |
|---|---|---|---|---|
| 0 | ASTRO_OK | success | returns value | `Ok` |
| -1 | ASTRO_ERR_ARG | null pointer, non-finite input, out-of-range argument | `RuntimeError` | `Err(Arg)` |
| -2 | ASTRO_ERR_NUMERIC | non-finite result or integrator failure | `RuntimeError` | `Err(Numeric)` |
| -3 | ASTRO_ERR_INTERNAL | unexpected exception (never crosses the boundary) | `RuntimeError` | `Err(Internal)` |
