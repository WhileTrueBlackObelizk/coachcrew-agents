# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The entries are grouped by the milestones in
[ROADMAP.md](ROADMAP.md) and were written from the git history (`git log v0.1.0-happy-path..v1.0.0`).

## [1.0.0] - 2026-12-11

### Added

- **M5 Resilience:** retry with exponential backoff and jitter, per-agent timeout, fallback chain (smaller model,
  then a deterministic template per worker), optional circuit breaker, one `run_agent` wrapper for every agent node,
  graceful degradation with partial plans and clear run statuses.
- **M6 Chaos:** `ChaosLLMClient` with timeout, exception, rate-limit, invalid-JSON, schema-violation, empty and
  slow-response faults; "fail first N attempts" and seeded random modes; chaos configs in YAML and the `--chaos` flag;
  a failure matrix (each worker times each fault), multi-fault and all-workers-down scenarios, and
  `scripts/run_failure_matrix.py`.
- **M7 Observability:** per-run trace context and structured events (start, retry, fallback, degrade), run report JSON in
  `runs/`, optional LangSmith tracing behind an environment flag.
- **M8 API and approval:** FastAPI app with `/health` and `POST /plan`; optional human approval with checkpointing
  (interrupt and resume); `scripts/benchmark_parallel.py` (measured with simulated latency only).
- **M9 Release:** `FAILURE_HANDLING.md`, `ARCHITECTURE.md`, `COSTS.md`, a README demo and disclaimer, a Dockerfile
  and `docker-compose.yml`, a coverage floor and a `failure-matrix` CI job, and the circuit breaker setting
  `CIRCUIT_BREAKER_ENABLED` (off by default).

## [0.1.0-happy-path] - tag `v0.1.0-happy-path`

### Added

- **M0 Setup:** `pyproject.toml` with uv and the src layout, ruff, mypy and pytest configuration, GitHub Actions CI,
  settings from `.env` (`.env.example`), structured JSON logging with run ids and redaction of secrets.
- **M1 Domain:** `ClientProfile`, `TrainingPlan`, `NutritionPlan`, `RecoveryPlan`, `RunReport` models; example client
  profiles; deterministic training, nutrition and safety rules with tests.
- **M2 LLM layer:** `LLMClient` interface, `FakeLLMClient` with scripted answers, Ollama and hosted API clients,
  provider factory, error taxonomy (retryable and non-retryable), structured-output helper with Pydantic validation and
  one repair request.
- **M3 Agents:** planner, training, nutrition and recovery workers, aggregator, rule-based evaluator with an optional
  LLM-judge criterion; node tests with `FakeLLMClient`.
- **M4 Orchestration:** typed graph state with reducers for parallel results; planner, parallel workers, aggregator and
  evaluator graph with a revision loop (at most 2 rounds, targeted routing); Mermaid export; `coachcrew plan` CLI;
  happy-path and evaluator-loop integration tests; README skeleton.
