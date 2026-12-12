# coachcrew-agents

[![CI](https://github.com/WhileTrueBlackObelizk/coachcrew-agents/actions/workflows/ci.yml/badge.svg)](https://github.com/WhileTrueBlackObelizk/coachcrew-agents/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
![LangGraph](https://img.shields.io/badge/LangGraph-orchestration-1C3C3C)

A multi-agent pipeline built with **LangGraph** that turns a client profile into a 4-week training,
nutrition and recovery plan. It is built to **survive failures visibly**: a planner, three parallel workers,
an evaluator with deterministic rules, and a resilience wrapper around every agent call that adds timeouts,
retries with backoff, a fallback model and a deterministic template. Fault injection (chaos mode) proves it:
every failure is injected on purpose, and the `RunReport` shows what happened to each agent.

## Highlights

- **Resilience wrapper:** every agent call goes through one `run_agent` wrapper with a per-attempt timeout, retries
  with exponential backoff and jitter, a fallback model and a deterministic template.
- **Chaos mode:** timeout, exception, rate-limit, invalid JSON, schema-violation, empty and slow faults are injected
  from YAML scenarios, either by failing the first N attempts or from a seed, so every failure is reproducible.
- **Graceful degradation:** a failing worker does not sink the plan. The `RunReport` gives each agent a status
  (`ok`, `retried_ok`, `fallback_used`, `degraded`, `failed`, `timed_out`), and the plan is still delivered.
- **Targeted evaluator loop:** deterministic rules flag sections, and only the flagged section goes back to its
  worker, for at most 2 revision rounds.
- **Human-in-the-loop approval:** an optional approval step uses LangGraph checkpointing (interrupt and resume),
  tested for approval, rejection and resume.
- **Offline tests:** the suite needs no keys and no network (`FakeLLMClient`, injectable clocks and sleeps); live
  tests are opt-in.
- **Measured quality:** 488 tests pass and total coverage is 97% (measured 2026-12-12 with
  `uv run pytest --cov=coachcrew -q`; the CI gate is 85 %).

> **Disclaimer:** Educational demo, not medical or nutrition advice. The example profiles are fictional.

**Status:** v1.0.0 is released and milestones M0 to M9 are all done. See [ROADMAP.md](ROADMAP.md) and
[CHANGELOG.md](CHANGELOG.md).

## Architecture

A planner splits the client profile into tasks. Three workers (training, nutrition, recovery) run in
parallel, an aggregator (no model) merges their sections, and a deterministic evaluator checks the
rules. Flagged sections go back to their worker, at most 2 revision rounds.

The diagram below is exported from the compiled graph with `uv run coachcrew graph`
(source: [docs/graph.mmd](docs/graph.mmd)).

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	planner(planner)
	training(training)
	nutrition(nutrition)
	recovery(recovery)
	aggregator(aggregator)
	evaluator(evaluator)
	__end__([<p>__end__</p>]):::last
	__start__ --> planner;
	aggregator --> evaluator;
	evaluator -.-> __end__;
	evaluator -.-> nutrition;
	evaluator -.-> recovery;
	evaluator -.-> training;
	nutrition --> aggregator;
	planner -.-> __end__;
	planner -.-> nutrition;
	planner -.-> recovery;
	planner -.-> training;
	recovery --> aggregator;
	training --> aggregator;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

Every agent call goes through the same resilience wrapper. The order is: timeout per attempt, retry with
backoff for retryable errors, fallback model, template, and finally a degraded plan.

```mermaid
flowchart LR
    call([agent call]) --> timeout[timeout per attempt]
    timeout -->|answer| ok([ok / retried_ok])
    timeout -->|error| retry[retry with backoff and jitter]
    retry -->|retryable, attempts left| timeout
    retry -->|exhausted| fallback[fallback model]
    fallback -->|answer| fb([fallback_used])
    fallback -->|exhausted| template[deterministic template]
    template --> degrade([degraded])
    template -.->|planner has no template| failed([failed / timed_out])
```

## What happens when an agent fails?

- Each agent call has a timeout per attempt, retries retryable errors with exponential backoff and jitter,
  then tries a smaller fallback model, and finally uses a deterministic template.
- The **planner is required**. If it fails on every level, the run stops with `success: false` and an explicit `error`.
- The **workers degrade**. A section that falls back to its template marks the plan as `degraded`, and the other
  sections are still delivered.
- Every agent has a status in the `RunReport` (`ok`, `retried_ok`, `fallback_used`, `degraded`, `failed`, `timed_out`).

Error classes, the policies, the circuit breaker, real log excerpts and how to reproduce each scenario are in
[docs/FAILURE_HANDLING.md](docs/FAILURE_HANDLING.md).

## Quickstart

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env          # optional: set LLM_PROVIDER and API keys; the default is the offline fake provider
uv run coachcrew plan examples/profiles/beginner.json
uv run pytest
```

`coachcrew plan` prints a table of the agents, the evaluator verdict and a short plan summary.
Use `--json` for the full result, `--provider` to override `LLM_PROVIDER`, and `--chaos FILE` to inject faults
(see [examples/chaos/README.md](examples/chaos/README.md)). Each run is saved to `runs/` unless you pass `--no-save`.

### Docker

```bash
docker compose up --build     # API on http://localhost:8000 (GET /health, POST /plan)
```

The image runs the API as a non-root user with the offline fake provider. Put settings in `.env` (optional, see
`.env.example`); `docker-compose.yml` has a commented `ollama` service for a local model.

## Demo

Both runs use the offline fake provider (no keys, no network). The output is the terminal output of
`coachcrew plan` (stdout), copied verbatim with `COLUMNS=100` and `NO_COLOR=1`. The JSON log lines on stderr
are left out. `Duration ms` differs from run to run.

No recording is included yet. The text output below is copied from real runs; how to record a GIF is described in
[docs/DEMO.md](docs/DEMO.md).

### Before: a normal run

```bash
COLUMNS=100 NO_COLOR=1 uv run coachcrew plan examples/profiles/beginner.json --no-save
```

```text
                              Agents                               
┏━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━┓
┃ Agent     ┃ Status ┃ Attempts ┃ Duration ms ┃ Fallback ┃ Errors ┃
┡━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━┩
│ planner   │ ok     │ 1        │ 1.1         │ none     │        │
│ training  │ ok     │ 1        │ 1.5         │ none     │        │
│ nutrition │ ok     │ 1        │ 0.7         │ none     │        │
│ recovery  │ ok     │ 1        │ 0.6         │ none     │        │
│ evaluator │ ok     │ 0        │ 0.1         │ none     │        │
└───────────┴────────┴──────────┴─────────────┴──────────┴────────┘
Verdict: accepted (round 0, 0 violation(s))
Training days per week: 3
Daily kcal target: 2350
Rest days per week: 4
Section sources: training=llm, nutrition=llm, recovery=llm
Success: True, degraded: False
```

### After: a chaos run (nutrition times out on every model)

```bash
AGENT_TIMEOUT_SECONDS=1 COLUMNS=100 NO_COLOR=1 uv run coachcrew plan examples/profiles/beginner.json --chaos examples/chaos/nutrition_down.yaml --no-save
```

```text
Chaos mode: 1 agent(s) affected (seed=42)
                                               Agents                                               
┏━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━━┳━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Agent     ┃ Status   ┃ Attempts ┃ Duration ms ┃ Fallback ┃ Errors                                ┃
┡━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━━╇━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ planner   │ ok       │ 1        │ 1.1         │ none     │                                       │
│ training  │ ok       │ 1        │ 1.5         │ none     │                                       │
│ nutrition │ degraded │ 6        │ 9180.6      │ template │ LLMTimeoutError: nutrition timed out  │
│           │          │          │             │          │ after 1.0s; LLMTimeoutError:          │
│           │          │          │             │          │ nutrition timed out after 1.0s        │
│ recovery  │ ok       │ 1        │ 0.7         │ none     │                                       │
│ evaluator │ ok       │ 0        │ 0.1         │ none     │                                       │
└───────────┴──────────┴──────────┴─────────────┴──────────┴───────────────────────────────────────┘
Verdict: accepted (round 0, 0 violation(s))
Training days per week: 3
Daily kcal target: 2350
Rest days per week: 4
Section sources: training=llm, nutrition=template, recovery=llm
Success: True, degraded: True
```

The nutrition worker uses all 6 attempts (3 on the primary model, 3 on the fallback model) and then the template.
The plan is still delivered, with `degraded: True`. See [docs/FAILURE_HANDLING.md](docs/FAILURE_HANDLING.md).

## Project structure

```
src/coachcrew/
  agents/        planner, three workers, aggregator, evaluator, LLM judge
  api.py         FastAPI: GET /health, POST /plan
  cli.py         Typer commands: plan, graph, version
  fallbacks/     deterministic templates per section
  graph/         state, nodes, routing, graph build, pipeline run, approval, Mermaid export
  llm/           LLM client protocol, fake/Ollama/API clients, structured output, chaos decorator
  models/        Pydantic models for profiles, plans, verdicts and run reports
  observability/ log events, metrics, run report writer, optional tracing
  resilience/    errors, retry, timeout, fallback chain, circuit breaker, agent runner
  rules/         deterministic checks for training, safety and nutrition
tests/           unit, node, integration, failure and live tests (offline by default)
examples/        fictional client profiles and chaos scenarios
scripts/         failure matrix and parallel benchmark
results/         generated outputs of the scripts
docs/            spec, architecture, failure handling, decisions, observability, learning notes
```

## Tech stack

| Area | Choice |
|---|---|
| Language and tooling | Python 3.12, uv (lock file committed), hatchling build |
| Orchestration | LangGraph: typed state, parallel workers, revision loop, checkpointed approval |
| Models and config | Pydantic v2, pydantic-settings |
| LLM access | httpx (Ollama and hosted API clients), offline fake provider by default |
| Logging and tracing | structlog (JSON logs with redaction), optional LangSmith tracing |
| API and CLI | FastAPI with uvicorn, Typer with Rich |
| Quality | pytest with coverage gate, ruff, mypy in strict mode |
| Delivery | Docker and docker-compose, GitHub Actions CI |

## Failure matrix

Every worker times out, crashes or returns bad output in turn. "transient" means the first call of the
primary model fails. "permanent" means every call of the primary and the fallback model fails.
The table is generated by `uv run python scripts/run_failure_matrix.py --out results/failure_matrix.md`
and copied from that file:

- Date: 2026-12-11 19:43:14 UTC
- Git commit: 05e40ac
- Provider: fake
- Profile: examples/profiles/beginner.json
- Agent timeout: 0.05 s, retry base delay: 0.01 s, max attempts per model: 3, hang fault: 1.0 s, slow fault delay: 0.01 s
- transient: first call of the primary model fails; permanent: every call of the primary and fallback model fails

FakeLLM runs measure the pipeline logic, not model quality.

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

## Documentation

- [docs/spec.md](docs/spec.md): goal, acceptance criteria and non-goals
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, graph, state, resilience wrapper, LLM layer, approval
- [docs/FAILURE_HANDLING.md](docs/FAILURE_HANDLING.md): error taxonomy, policies, failure matrix, real logs
- [docs/OBSERVABILITY.md](docs/OBSERVABILITY.md): log events, run reports, counters, tracing
- [docs/COSTS.md](docs/COSTS.md): LLM calls per run, reading a run report, cost levers
- [docs/DECISIONS.md](docs/DECISIONS.md): short records of the implementation decisions
- [docs/LEARNING_NOTES.md](docs/LEARNING_NOTES.md): plain-language notes on what was built and why (German)
- [examples/chaos/README.md](examples/chaos/README.md): the chaos scenarios

## How this repo was built

The project was planned as a numbered roadmap ([ROADMAP.md](ROADMAP.md)) and split into small, self-contained
work packages with fixed shared contracts ([docs/work-packages/README.md](docs/work-packages/README.md)). Each
package was implemented in small Conventional Commits, and all checks (ruff, mypy, pytest) had to be green before
every commit. AI pair-programming assistance (Claude) was used during the build. Design decisions are recorded in
[docs/DECISIONS.md](docs/DECISIONS.md), and plain-language learning notes (in German) are in
[docs/LEARNING_NOTES.md](docs/LEARNING_NOTES.md).

## Costs

Model calls can cost money when you use a hosted provider. The default provider is `fake`, which makes no calls.
How to count the calls of a run and what the worst case is: [docs/COSTS.md](docs/COSTS.md).

## Disclaimer

This is an educational demo. The plans are generated from generic templates or a model and are **not medical,
nutrition or training advice**. Check any plan with a qualified professional before you follow it.

## Limitations

- The FakeLLM measures the pipeline logic (retries, fallbacks, degradation), not the quality of a model.
- The templates are generic. They are not personalized training or nutrition advice.
- The example profiles are fictional. No real client data is used or stored.
- The parallel benchmark uses simulated latency (see `results/benchmark_parallel.md`).
- The circuit breaker is off by default. Set `CIRCUIT_BREAKER_ENABLED=true` to use it in the CLI and the API.

## Author

**Suren Frey**: career changer to software development (Fachinformatiker Anwendungsentwicklung in training).
[GitHub](https://github.com/WhileTrueBlackObelizk)

## License

MIT, see [LICENSE](LICENSE).
