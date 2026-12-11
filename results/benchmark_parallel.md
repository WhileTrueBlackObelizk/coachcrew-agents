# Parallel vs sequential benchmark

- Machine: Linux-6.18.44-fc-v1523-x86_64-with-glibc2.39
- Processor: x86_64
- CPU count: 4
- Python: 3.12.3
- Date: 2026-12-11 19:42:08 UTC
- Git commit: 0052a80
- Simulated latency per LLM call: 0.2 s
- Runs: 5

| Variant | Median wall time (ms) | All runs (ms) |
|---|---|---|
| Parallel (real graph) | 412.9 | 419.3, 449.0, 412.9, 412.4, 412.5 |
| Sequential (planner, then 3 workers) | 806.0 | 805.9, 806.0, 806.7, 806.0, 805.8 |

Simulated latency (FakeLLM), not a real model.
