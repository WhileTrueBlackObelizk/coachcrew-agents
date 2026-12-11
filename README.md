# coachcrew-agents

A multi-agent pipeline built with **LangGraph** that turns a client profile into a
4-week training, nutrition and recovery plan, and that **visibly survives failures**:
fault injection, retries, timeouts, fallbacks and graceful degradation, proven by tests and logs.

> **Disclaimer:** Educational demo, not medical or nutrition advice. The example profiles are fictional.

🚧 Work in progress. See [ROADMAP.md](ROADMAP.md). Retries, timeouts, fallbacks, chaos injection,
the FastAPI service and Docker are coming in M5–M9.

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

## Quickstart

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env          # optional: set LLM_PROVIDER and API keys; the default is the offline fake provider
uv run coachcrew plan examples/profiles/beginner.json
uv run pytest
```

`coachcrew plan` prints a table of the agents, the evaluator verdict and a short plan summary.
Use `--json` for the full result and `--provider` to override `LLM_PROVIDER`.

## Project structure

```
src/coachcrew/
  agents/      planner, three workers, aggregator, evaluator, LLM judge
  graph/       state, nodes, routing, graph build, pipeline run, Mermaid export
  llm/         LLM client protocol, fake/Ollama/API clients, structured output
  models/      Pydantic models for profiles, plans, verdicts and run reports
  rules/       deterministic checks for training, safety and nutrition
  resilience/  errors (retry, timeout, fallback and circuit breaker come in M5)
  cli.py       Typer commands: plan, graph
tests/         unit, node and integration tests (offline, no real LLM)
examples/      fictional client profiles
docs/          spec, decisions, learning notes, work packages, graph.mmd
```

## Roadmap

The milestones and their status are in [ROADMAP.md](ROADMAP.md). Design decisions are in
[docs/DECISIONS.md](docs/DECISIONS.md), and the plain-language notes are in
[docs/LEARNING_NOTES.md](docs/LEARNING_NOTES.md).

## License

MIT, see [LICENSE](LICENSE).
