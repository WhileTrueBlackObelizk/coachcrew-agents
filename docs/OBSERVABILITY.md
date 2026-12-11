# Observability

How a CoachCrew run is observed: structured log events, the run report file, per-run counters and optional tracing.

## Log events

Every event is one JSON line on stderr (structlog). The run_id is added to each line automatically.
Events are only written through `log_event` (see `src/coachcrew/observability/events.py`), which rejects unknown names.

| Event | Level | Typical fields |
|---|---|---|
| `run_started` / `run_finished` | info | `client_id`; `success`, `degraded` |
| `agent_started` / `agent_succeeded` | info | `agent`, `attempt` |
| `agent_retry` | warning | `agent`, `attempt`, `delay_s`, `error` |
| `agent_timeout` / `agent_failed` | warning | `agent`, `attempt`, `error` |
| `fallback_used` | warning | `agent`, `attempt` |
| `agent_degraded` | warning | `agent`, `attempt` (the template was used) |
| `circuit_open` | warning | `agent` |
| `evaluator_verdict` | info | `decision`, `round`, `violations` |
| `chaos_fault_injected` | warning | `agent`, `fault`, `call_number` (chaos mode only) |
| `tracing_disabled` | warning | `reason` (LANGSMITH_TRACING is set but no API key; tracing stays off) |

Rules for every field:

- `error` is sanitized: `<ErrorClass>: <first line of message>`, at most 200 characters, no profile text.
- Keys that contain `api_key`, `token`, `secret`, `password` or `notes` are replaced by `[REDACTED]`. Token counts (`input_tokens`, ...) are not redacted.
- The client's `notes` are never logged. The tests in `tests/failure/test_log_events.py` check that a secret note and a fake API key appear in no captured event.

## Excerpt from a real run

Command (fake provider, one transient nutrition timeout from the chaos example):

```bash
AGENT_TIMEOUT_SECONDS=1 LOG_LEVEL=INFO uv run coachcrew plan examples/profiles/beginner.json --chaos examples/chaos/timeout_nutrition.yaml
```

Date: 2026-12-11. Code state: commit `47151e0`. The lines below are copied verbatim from stderr
(the run_id `db9e69caf624` is the one of this run; the timestamps are from this run):

```json
{"agent": "nutrition", "event": "agent_started", "run_id": "db9e69caf624", "level": "info", "timestamp": "2026-12-11T19:35:33.235771Z"}
{"agent": "nutrition", "fault": "timeout", "call_number": 1, "event": "chaos_fault_injected", "run_id": "db9e69caf624", "level": "warning", "timestamp": "2026-12-11T19:35:33.236396Z"}
{"agent": "recovery", "event": "agent_started", "run_id": "db9e69caf624", "level": "info", "timestamp": "2026-12-11T19:35:33.236451Z"}
{"agent": "recovery", "attempt": 1, "event": "agent_succeeded", "run_id": "db9e69caf624", "level": "info", "timestamp": "2026-12-11T19:35:33.237174Z"}
{"agent": "nutrition", "attempt": 1, "delay_s": 0.5422210925762524, "error": "LLMTimeoutError: nutrition timed out after 1.0s", "event": "agent_retry", "run_id": "db9e69caf624", "level": "warning", "timestamp": "2026-12-11T19:35:34.237804Z"}
{"agent": "nutrition", "attempt": 2, "event": "agent_succeeded", "run_id": "db9e69caf624", "level": "info", "timestamp": "2026-12-11T19:35:34.782848Z"}
{"decision": "accepted", "round": 0, "violations": 0, "event": "evaluator_verdict", "run_id": "db9e69caf624", "level": "info", "timestamp": "2026-12-11T19:35:34.784054Z"}
{"success": true, "degraded": false, "event": "run_finished", "run_id": "db9e69caf624", "level": "info", "timestamp": "2026-12-11T19:35:34.784884Z"}
```

Reading it: the nutrition worker gets `chaos_fault_injected` (timeout on call 1), then `agent_retry` after
a 0.54 s backoff, then `agent_succeeded` with `attempt: 2`. The status in the report is `retried_ok`.

Note: every agent logs `agent_succeeded` exactly once per successful run. The agent runner (`run_agent`) is the single
source of agent events, and a test in `tests/failure/test_log_events.py` checks this for a happy run.

## Run reports in `runs/`

Each CLI run writes `runs/<UTC timestamp>_<run_id>.json` with the `plan` and the `report`. The client profile is not
included. Use `--no-save` to skip the file. The `runs/` folder is git-ignored.

The report contains `agents` (one record per agent: `status`, `attempts`, `duration_ms`, `errors`,
`fallback_level`), `verdict`, `revision_rounds`, `degraded`, `success` and `llm_calls`.

**LLM calls per run:** `report.llm_calls` is the sum of `agents[*].attempts`, which includes the attempts on the
fallback model. For the run above the report says `llm_calls: 5` (planner 1, training 1, nutrition 2, recovery 1,
evaluator 0).

## Counters

`RunMetrics.from_report(report)` in `src/coachcrew/observability/metrics.py` computes `llm_calls`, `retries`,
`fallbacks`, `degraded_sections` and `timeouts` from a saved report. The definitions are in the class docstring.
A retried timeout that later succeeded is not in the report, so `timeouts` does not count it.

## Optional tracing with LangSmith

Tracing is off by default and needs no code change. To use it:

1. Install the optional extra: `uv sync --extra tracing`.
2. Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY=...` in `.env` (see `.env.example`).

`configure_tracing` in `src/coachcrew/observability/tracing.py` sets the LangSmith environment variables only when
the flag and a non-empty key are both set. Without a key it logs a warning and stays off. The key is never logged.
No trace was recorded for this document (no key was used), so no trace numbers are given here.
