# Specification: coachcrew-agents

## Goal

A multi-agent pipeline built with **LangGraph** that turns a client profile (goal, fitness level,
available days, equipment, limitations/injuries, dietary preferences) into a personalized
**4-week training + nutrition + recovery plan** as structured, validated output.

The headline feature is **reliability engineering for LLM agents**: the pipeline visibly survives
failures (timeouts, crashes, rate limits, invalid/empty/schema-violating output, slow responses)
and proves it with tests, logs and a machine-readable `RunReport`.

## Architecture (summary)

- **Planner** splits the request into sub-tasks and constraints (required agent).
- **Workers** `training`, `nutrition`, `recovery` run in parallel (fan-out via LangGraph `Send`).
- **Aggregator** merges worker results into one `FullPlan` (fan-in).
- **Evaluator** checks the plan with deterministic rules (+ optional LLM judge) and sends targeted
  feedback to the responsible worker only; max 2 revision rounds, then `accepted_with_warnings`.
- **Resilience wrapper** `run_agent(...)` around every agent: timeout → retry with exponential
  backoff + jitter (retryable errors only) → fallback model → deterministic template → degrade.
- **Chaos mode** (`ChaosLLMClient`) injects faults deterministically ("fail first N attempts") or
  seeded-randomly.
- Optional **human approval** step using LangGraph interrupt/checkpointing.

## Non-goals

- Medical or nutrition advice (README disclaimer: "Educational demo, not medical or nutrition advice").
- Real client data (all example profiles are fictional).
- Production deployment.

## Acceptance criteria

1. `uv run coachcrew plan examples/profiles/beginner.json` prints a plan and a `RunReport`
   using the offline `fake` provider (no network, no keys).
2. `uv run coachcrew plan ... --chaos examples/chaos/timeout_nutrition.yaml` shows retries,
   fallback/degradation and a final `RunReport` with per-agent statuses
   (`ok | retried_ok | fallback_used | degraded | failed | timed_out`).
3. Planner failure after all fallbacks yields an explicit, non-silent failure (`success=false`, `error` set).
4. A worker failure after all fallbacks yields a partial plan with `degraded=true` and the failed
   section marked as `template` or `unavailable`.
5. The evaluator routes feedback only to the worker whose section has violations; at most 2 revision rounds.
6. Failure matrix tests (each worker × each fault type) exist and pass offline.
7. `POST /plan` (FastAPI) returns plan + RunReport; `/health` works.
8. CI runs ruff, ruff format check, mypy and pytest (with coverage threshold) without network or paid APIs.
9. No secrets in the repo; `.env.example` lists names only.
10. All numbers in docs come from scripts in this repo; otherwise `TBD (not measured yet)`.
11. Tagged `v1.0.0` release with a changelog written from the real commit history.
