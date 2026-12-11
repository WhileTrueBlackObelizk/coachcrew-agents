# Architecture

How CoachCrew is put together: the components, the LangGraph flow, the state, the parallel fan-out and the
revision loop, the resilience wrapper, the LLM layer, the human approval step and the entry points (CLI and API).
The rules and the reasons behind them are in [DECISIONS.md](DECISIONS.md); the failure behavior is in
[FAILURE_HANDLING.md](FAILURE_HANDLING.md).

## Components

| Component | Module | Model calls | Role |
|---|---|---|---|
| Planner | `agents/planner.py` | 1 (resilience chain) | Splits the client profile into one task per worker |
| Training, nutrition, recovery workers | `agents/*_worker.py` | 1 each (resilience chain) | Write one section of the plan; they run in parallel |
| Aggregator | `agents/aggregator.py` | none | Merges the worker results into one `FullPlan` |
| Evaluator | `agents/evaluator.py` | none | Runs the deterministic rules and decides accept, revise or accept with warnings |
| LLM judge | `agents/judge.py` | optional | Advisory score for soft criteria; never changes the decision (D-010) |
| Approval | `graph/approval.py` | none | Optional pause with `interrupt()` until a reviewer answers |
| Resilience | `resilience/` | none | Timeout, retry, fallback chain, template, circuit breaker, error taxonomy |
| LLM layer | `llm/` | none | Client protocol, fake/Ollama/API clients, structured output, chaos decorator |
| Observability | `observability/` | none | Log events, run report file, counters, optional LangSmith tracing |
| Entry points | `cli.py`, `api.py` | none | CLI commands `plan`, `graph`, `version`; API `GET /health`, `POST /plan` |

Rules (`rules/`) are pure functions `check_*(plan, profile) -> list[RuleViolation]` (D-006). The evaluator calls
`check_plan`. The workers and templates only use constants from the rule modules (tag lists, nutrition ranges).

## Folder map

```
src/coachcrew/
  agents/        planner, three workers, aggregator, evaluator, LLM judge, prompts
  api.py         FastAPI app: GET /health, POST /plan
  cli.py         Typer commands: plan, graph, version
  config.py      Settings (pydantic-settings, SecretStr for keys)
  fallbacks/     deterministic templates, one per section
  graph/         state, nodes, routing, build, run, approval, deps, Mermaid export
  llm/           LLMClient protocol, fake/Ollama/API clients, structured output, chaos decorator
  logging_setup.py  structlog JSON logs with redaction (D-003)
  models/        Pydantic models: profile, planner output, plan, verdict, run report
  observability/ log events, metrics, report writer, tracing
  resilience/    errors, retry, timeout, fallback chain, circuit breaker, agent runner
  rules/         deterministic checks for training, safety and nutrition
tests/           unit, node, integration (graph, API), failure and live tests (offline by default, no real LLM)
examples/        fictional client profiles and chaos scenarios
scripts/         failure matrix and parallel benchmark (results are written to results/)
docs/            spec, decisions, architecture, failure handling, observability, work packages
```

## Graph

The graph is exported from the compiled LangGraph with `uv run coachcrew graph` (source: `docs/graph.mmd`).
Nodes: `planner`, `training`, `nutrition`, `recovery` (workers), `aggregator`, `evaluator`, and `approval`
(only when the graph is built with `with_approval=True`).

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

## State and reducers

`GraphState` (`graph/state.py`) is the one dictionary that all nodes read and write. Nodes return only the keys they
change, and LangGraph merges them:

- `worker_results` uses `merge_dicts`: each worker writes its own section key, so parallel writes do not clash.
- `agent_records` uses `merge_records`: the record of one agent is added to the older one. Attempts and durations add
  up and errors are concatenated, so a worker that runs again in a revision round keeps its full history.
- Other keys (`profile`, `planner_output`, `plan`, `verdict`, `revision_round`, `pending_feedback`, `error`, `approval`)
  are overwritten by the newest value.

## Send fan-out and targeted revision

Routing is in `graph/routing.py`:

1. `route_after_planner` returns one `Send` per section (`training`, `nutrition`, `recovery`), so the three workers run in
   the same LangGraph step. If the planner set `error`, the route goes to `END` instead.
2. Each worker has an edge to `aggregator`. The aggregator runs after the workers of a step are done and builds the
   `FullPlan` (no model call).
3. The evaluator returns a verdict. `route_after_evaluator` sends a `Send` only to the sections that have feedback in
   `pending_feedback`, with that feedback as input. Other sections keep their previous result.
4. The loop stops after `max_revision_rounds` (default 2, D-011). The plan is then accepted with warnings.

## Resilience wrapper

Every agent call (planner and workers) goes through `run_agent` (`resilience/runner.py`). The timeout is applied per
attempt, inside the retry loop (D-012). Only retryable errors are retried (`resilience/errors.py`). When the primary
model has no answer, the next level is tried, and the last level is the deterministic template.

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

The planner has no template, so its last level ends as `failed` or `timed_out`. The run then stops (D-013).
Workers always end with an answer, a template (`degraded`) or `unavailable` in the plan.

## LLM layer and chaos decorator

- `LLMClient` (`llm/base.py`) is a protocol with one async method, `complete(LLMRequest) -> LLMResponse`.
- Clients: `FakeLLMClient` (default, offline), `OllamaClient`, and the API clients for Anthropic and OpenAI. The API clients
  use `httpx` directly and map errors to the taxonomy in one place (D-008).
- `complete_structured` (`llm/structured.py`) validates the answer against a Pydantic model. It sends one repair request
  for invalid JSON or schema violations (D-007).
- `ChaosLLMClient` (`llm/chaos.py`) is a decorator: it wraps any `LLMClient` and injects the configured faults. It is applied
  in `graph/deps.py` to the primary client, and to the fallback client when `apply_to_fallback` is set. The agent code
  does not know that chaos exists.

## Human approval

With `build_graph(..., with_approval=True, checkpointer=...)` a finished plan goes to the `approval` node
(`graph/approval.py`). The node calls `interrupt()` with the plan and the verdict, so the run pauses. `resume_pipeline`
(`graph/run.py`) resumes it with `Command(resume=...)`. Approved keeps the plan. Rejected sets `error`. The CLI uses
`InMemorySaver`, so nothing is written to disk (D-016). The checkpointer is required when approval is on.

## Entry points

- **CLI** (`coachcrew plan PROFILE`): runs the pipeline, prints the agent table and the verdict, writes one run report file
  to `runs/` unless `--no-save`. Options: `--provider`, `--json`, `--chaos FILE`, `--approve`.
- **CLI** (`coachcrew graph`): writes the Mermaid export of the graph to `docs/graph.mmd`.
- **API** (`api.py`): `GET /health` and `POST /plan`. The response is the `PipelineResult` (plan and `RunReport`).
  The API has no approval step.
