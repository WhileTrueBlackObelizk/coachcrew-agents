# Failure handling

How CoachCrew reacts when an agent (planner, training, nutrition, recovery) fails. The short version:
the planner is required, the three workers can degrade to a template, and every outcome is recorded
in the `RunReport` with one status per agent.

Every number and log line below comes from a command run for this document (date 2026-12-11, code
commit `05e40ac`, fake provider, `examples/profiles/beginner.json`). FakeLLM runs show the pipeline
logic, not model quality.

## Error taxonomy

All errors live in `src/coachcrew/resilience/errors.py`. Each class has a `retryable` flag, and the retry
helper and the agent runner use `is_retryable()` instead of guessing from the exception type.

| Class | Retryable | Typical cause |
|---|---|---|
| `LLMConnectionError` | yes | network error, provider unreachable |
| `RateLimitError` | yes | HTTP 429 from the provider; `retry_after` is respected (capped at `max_delay`) |
| `LLMTimeoutError` | yes | one call took longer than `AGENT_TIMEOUT_SECONDS` (per attempt) |
| `InvalidOutputError` | yes | answer is not valid JSON (one repair call is made first, see D-007) |
| `SchemaValidationError` | yes | valid JSON that does not match the Pydantic model |
| `EmptyOutputError` | yes | empty answer (not repaired, retried) |
| `LLMError` | yes | base class for provider errors that are worth another try |
| `ConfigurationError` | no | missing API key or invalid settings |
| `CircuitOpenError` | no | the circuit breaker of this agent is open |
| `AgentFailedError` / `PlannerFailedError` | no | raised after all levels of an agent have failed |
| `CoachCrewError` | no | base class for all project errors |

Non-retryable errors skip the retry loop and go straight to the next level (for example
`exception` faults in the failure matrix below use 2 attempts: one on the primary model and one on the
fallback model).

## Resilience wrapper order

Every agent call goes through `run_agent` in `src/coachcrew/resilience/runner.py`. For each attempt the
timeout wraps only that single call, so every attempt gets its own time limit (D-012).

```mermaid
flowchart TD
    A[Agent call] --> B[Primary model: one attempt with timeout]
    B -->|answer| OK[status ok or retried_ok]
    B -->|retryable error or timeout| C{attempts left?}
    C -->|yes| D[Backoff with jitter] --> B
    C -->|no| E[Fallback model: same timeout and retry]
    B -->|non-retryable error| E
    E -->|answer| FB[status fallback_used]
    E -->|all attempts failed| F{template exists?}
    F -->|yes| T[Deterministic template] --> DG[status degraded]
    F -->|no| X[status failed or timed_out]
```

Default settings: `AGENT_TIMEOUT_SECONDS` 30 s, `MAX_RETRIES` 2 (so 3 attempts per model),
retry base delay 0.5 s, doubled per attempt, capped at 8 s, plus up to 10 % jitter (`RetryPolicy` defaults).

The planner has no template, so if all its levels fail the status is `failed` (or `timed_out` when the last
error was a timeout). Workers always have a template in the pipeline, so for them `failed` only appears when
no runtime is configured.

## Status meanings

| Status | Meaning |
|---|---|
| `ok` | the primary model answered on the first attempt |
| `retried_ok` | the primary model answered after at least one retry |
| `fallback_used` | the primary model failed, the fallback model answered |
| `degraded` | every LLM level failed, the deterministic template was used |
| `failed` | nothing worked and there is no template (planner) |
| `timed_out` | nothing worked and the last error was a timeout (planner) |

## Degradation policy

See D-013 in `docs/DECISIONS.md`.

- **Planner is required.** If all its levels fail, the run ends with `success=false` and
  `error = "planner failed after all fallbacks: ..."`. No worker is called.
- **Workers are degradable.** A section comes from the template (`section_sources: template`) or is missing
  (`unavailable`). The plan is marked `degraded` with a warning, and the other sections are still delivered.
- **All workers down.** All three sections come from templates. The plan is degraded but still delivered.
- **Worker fails in a revision round.** The earlier result of that section is kept, and the plan gets a warning
  `"<section>: revision failed, kept the previous version"`.
- **`RunReport.degraded`** is true when the plan is degraded or a worker ended as `degraded`, `failed` or `timed_out`.

## Circuit breaker

`CircuitBreaker` in `src/coachcrew/resilience/circuit_breaker.py` is a per-agent breaker: after
`failure_threshold` (default 3) failures in a row it opens, and after `reset_timeout` (default 30 s) it lets one
trial call through (half-open). An open breaker raises `CircuitOpenError` and logs `circuit_open`.

**Current state:** the breaker is off by default. Set `CIRCUIT_BREAKER_ENABLED=true` in `.env` (or the environment)
to turn it on; `graph/deps.py` passes the setting to `AgentRuntime.use_circuit_breaker`, so the CLI and the API
then use it too.

## Chaos modes

Chaos mode (`ChaosLLMClient` in `src/coachcrew/llm/chaos.py`) wraps the LLM client and injects faults
deterministically or at random with a seed. Fault types: `timeout`, `exception`, `rate_limit`,
`invalid_json`, `schema_violation`, `empty`, `slow`.

Per agent you set `fault` plus either `fail_first_n` (fail the first N calls, then answer) or `probability`
(seeded random). `apply_to_fallback: true` also wraps the fallback model, so the fault survives the fallback.
`hang_seconds` is how long a `timeout` fault blocks.

## Failure matrix

The matrix runs the real pipeline for every worker and fault, in two modes:

- **transient:** the first call of the primary model fails.
- **permanent:** every call of the primary and the fallback model fails.

Regenerate it with `uv run python scripts/run_failure_matrix.py --out results/failure_matrix.md`
(the file also has the date, commit and timings used). The table below is copied from that file:

| Mode | Worker | Fault | Final status | Attempts | Fallback level | Plan delivered |
|---|---|---|---|---|---|---|
| transient | training | timeout | retried_ok | 2 | none | yes |
| transient | training | exception | fallback_used | 2 | fallback_model | yes |
| transient | training | rate_limit | retried_ok | 2 | none | yes |
| transient | training | invalid_json | ok | 1 | none | yes |
| transient | training | schema_violation | ok | 1 | none | yes |
| transient | training | empty | retried_ok | 2 | none | yes |
| transient | training | slow | ok | 1 | none | yes |
| transient | nutrition | timeout | retried_ok | 2 | none | yes |
| transient | nutrition | exception | fallback_used | 2 | fallback_model | yes |
| transient | nutrition | rate_limit | retried_ok | 2 | none | yes |
| transient | nutrition | invalid_json | ok | 1 | none | yes |
| transient | nutrition | schema_violation | ok | 1 | none | yes |
| transient | nutrition | empty | retried_ok | 2 | none | yes |
| transient | nutrition | slow | ok | 1 | none | yes |
| transient | recovery | timeout | retried_ok | 2 | none | yes |
| transient | recovery | exception | fallback_used | 2 | fallback_model | yes |
| transient | recovery | rate_limit | retried_ok | 2 | none | yes |
| transient | recovery | invalid_json | ok | 1 | none | yes |
| transient | recovery | schema_violation | ok | 1 | none | yes |
| transient | recovery | empty | retried_ok | 2 | none | yes |
| transient | recovery | slow | ok | 1 | none | yes |
| permanent | training | timeout | degraded | 6 | template | yes |
| permanent | training | exception | degraded | 2 | template | yes |
| permanent | training | rate_limit | degraded | 6 | template | yes |
| permanent | training | invalid_json | degraded | 6 | template | yes |
| permanent | training | schema_violation | degraded | 6 | template | yes |
| permanent | training | empty | degraded | 6 | template | yes |
| permanent | training | slow | ok | 1 | none | yes |
| permanent | nutrition | timeout | degraded | 6 | template | yes |
| permanent | nutrition | exception | degraded | 2 | template | yes |
| permanent | nutrition | rate_limit | degraded | 6 | template | yes |
| permanent | nutrition | invalid_json | degraded | 6 | template | yes |
| permanent | nutrition | schema_violation | degraded | 6 | template | yes |
| permanent | nutrition | empty | degraded | 6 | template | yes |
| permanent | nutrition | slow | ok | 1 | none | yes |
| permanent | recovery | timeout | degraded | 6 | template | yes |
| permanent | recovery | exception | degraded | 2 | template | yes |
| permanent | recovery | rate_limit | degraded | 6 | template | yes |
| permanent | recovery | invalid_json | degraded | 6 | template | yes |
| permanent | recovery | schema_violation | degraded | 6 | template | yes |
| permanent | recovery | empty | degraded | 6 | template | yes |
| permanent | recovery | slow | ok | 1 | none | yes |

Reading it: every transient fault is recovered (either `retried_ok`, `ok` or `fallback_used`). Every permanent
fault except `slow` ends as `degraded` with the template, and the plan is still delivered. `slow` is below the
timeout (`slow` delay 0.01 s, timeout 0.05 s), so it is `ok`.

## Real log excerpts

Both runs use `AGENT_TIMEOUT_SECONDS=1` and `LOG_LEVEL=INFO`, with `--no-save`. Lines are copied verbatim from stderr;
`...` marks omitted lines of the same run.

### Nutrition times out on every model (`nutrition_down.yaml`)

```bash
AGENT_TIMEOUT_SECONDS=1 LOG_LEVEL=INFO uv run coachcrew plan examples/profiles/beginner.json --chaos examples/chaos/nutrition_down.yaml --no-save
```

```json
{"agent": "nutrition", "event": "agent_started", "run_id": "3491d2c70bfd", "level": "info", "timestamp": "2026-12-11T19:43:16.894742Z"}
{"agent": "nutrition", "fault": "timeout", "call_number": 1, "event": "chaos_fault_injected", "run_id": "3491d2c70bfd", "level": "warning", "timestamp": "2026-12-11T19:43:16.895293Z"}
...
{"agent": "nutrition", "attempt": 1, "delay_s": 0.5422210925762524, "error": "LLMTimeoutError: nutrition timed out after 1.0s", "event": "agent_retry", "run_id": "3491d2c70bfd", "level": "warning", "timestamp": "2026-12-11T19:43:17.896556Z"}
...
{"agent": "nutrition", "attempt": 6, "event": "agent_degraded", "run_id": "3491d2c70bfd", "level": "warning", "timestamp": "2026-12-11T19:43:26.077440Z"}
{"decision": "accepted", "round": 0, "violations": 0, "event": "evaluator_verdict", "run_id": "3491d2c70bfd", "level": "info", "timestamp": "2026-12-11T19:43:26.078579Z"}
{"success": true, "degraded": true, "event": "run_finished", "run_id": "3491d2c70bfd", "level": "info", "timestamp": "2026-12-11T19:43:26.079349Z"}
```

The nutrition worker times out 6 times (3 attempts on the primary model, 3 on the fallback model), then the
template is used. The run still succeeds with `degraded: true`. The console table shows `nutrition | degraded | 6 | template`.

### Planner crashes on every model (`planner_down.yaml`)

```bash
AGENT_TIMEOUT_SECONDS=1 LOG_LEVEL=INFO uv run coachcrew plan examples/profiles/beginner.json --chaos examples/chaos/planner_down.yaml --no-save
```

```json
{"agent": "planner", "fault": "exception", "call_number": 1, "event": "chaos_fault_injected", "run_id": "31df7ba35bd9", "level": "warning", "timestamp": "2026-12-11T19:43:30.432646Z"}
{"agent": "planner", "attempt": 2, "error": "RuntimeError: chaos: injected crash", "event": "agent_failed", "run_id": "31df7ba35bd9", "level": "warning", "timestamp": "2026-12-11T19:43:30.433198Z"}
{"success": false, "degraded": false, "event": "run_finished", "run_id": "31df7ba35bd9", "level": "info", "timestamp": "2026-12-11T19:43:30.434107Z"}
```

The run ends with `success: false` and the message `Run failed: planner failed after all fallbacks: RuntimeError: chaos: injected crash`.
The process exits with code 1. No worker is called.

## How to reproduce each scenario

Each scenario is a YAML file in `examples/chaos/` (see its README for the expected behavior). Run it with:

```bash
AGENT_TIMEOUT_SECONDS=1 uv run coachcrew plan examples/profiles/beginner.json --chaos examples/chaos/<file>.yaml --no-save
```

| File | Scenario | Expected status |
|---|---|---|
| `timeout_nutrition.yaml` | nutrition times out once | nutrition `retried_ok` |
| `nutrition_down.yaml` | nutrition times out on every model | nutrition `degraded`, plan delivered |
| `flaky_all.yaml` | all workers fail at random (seed 42) | mixed statuses, plan delivered |
| `invalid_json_training.yaml` | training returns broken JSON once | training `ok` (repair call) |
| `planner_down.yaml` | planner crashes on every model | run fails, exit code 1 |
| `all_workers_down.yaml` | every worker crashes on every model | all sections `template`, plan degraded |

Timeouts need a short `AGENT_TIMEOUT_SECONDS` (the chaos files use `hang_seconds: 5`; the chaos README suggests 2).

The same behavior is covered offline by the tests in `tests/failure/` (`test_failure_matrix.py`,
`test_degradation.py`, `test_planner_failure.py`, `test_multi_fault.py`, `test_log_events.py`).
