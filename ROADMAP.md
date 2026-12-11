# ROADMAP

Numbered checklist. One item = at least one commit (items may be split into several commits, never dropped).
Tick an item (`[x]`) in the same commit that completes it. Work packages for executing these steps:
[docs/work-packages/](docs/work-packages/README.md).

## M0 — Setup
- [x] 1. `chore: initialize repository with .gitignore, LICENSE and README stub`
- [x] 1a. `docs: add spec.md, ROADMAP.md and work packages` (planning step, moved before code)
- [x] 2. `chore: add pyproject.toml with uv and src layout`
- [x] 3. `chore: configure ruff, mypy and pytest (incl. pytest-asyncio)`
- [x] 4. `ci: add GitHub Actions workflow`
- [x] 5. `feat(config): add settings and .env.example`
- [x] 6. `feat(logging): add structured JSON logging with run_id context`
- [x] 7. `docs: add DECISIONS.md and LEARNING_NOTES.md` (spec.md and ROADMAP.md came with 1a)

## M1 — Domain models and deterministic rules
- [x] 8. `feat(models): add ClientProfile model with validation`
- [x] 9. `feat(models): add TrainingPlan, NutritionPlan and RecoveryPlan models`
- [x] 10. `feat(models): add RunReport, AgentStatus and EvaluatorVerdict models`
- [x] 11. `docs(examples): add example client profiles`
- [x] 12. `feat(rules): add training rules (days vs availability, rest days, volume bounds)`
- [x] 13. `feat(rules): add limitation/injury exclusion rules`
- [x] 14. `feat(rules): add nutrition range rules (configurable, no medical claims)`
- [x] 15. `test(rules): add unit tests for all rules incl. edge cases`

## M2 — LLM layer
- [x] 37. `feat(resilience): add error taxonomy (retryable vs non-retryable)` (moved here: the LLM layer raises these errors)
- [x] 16. `feat(llm): add LLMClient interface and response types`
- [x] 17. `feat(llm): add FakeLLMClient with scripted responses`
- [x] 18. `feat(llm): add Ollama client`
- [x] 19. `feat(llm): add optional API client selected via .env`
- [x] 20. `feat(llm): add structured-output helper with Pydantic validation and repair-once strategy`
- [x] 21. `test(llm): test structured-output validation failures`

## M3 — Agents (happy path first)
- [x] 22. `feat(agents): add planner agent producing sub-tasks and constraints`
- [x] 23. `feat(agents): add training worker`
- [x] 24. `feat(agents): add nutrition worker`
- [x] 25. `feat(agents): add recovery/mobility worker`
- [x] 26. `feat(agents): add aggregator merging worker outputs`
- [x] 27. `feat(agents): add evaluator using deterministic rules`
- [x] 28. `feat(agents): add optional LLM-judge criteria to the evaluator`
- [x] 29. `test(agents): test each agent node with FakeLLM`

## M4 — LangGraph orchestration
- [x] 30. `feat(graph): define typed graph state with reducers for parallel results`
- [x] 31. `feat(graph): build planner → parallel workers → aggregator → evaluator graph`
- [x] 32. `feat(graph): add evaluator feedback loop with max 2 revision rounds and targeted routing`
- [x] 33. `feat(graph): export Mermaid diagram`
- [x] 34. `feat(cli): add coachcrew plan command`
- [x] 35. `test(graph): add happy-path and evaluator-loop integration tests`
- [x] 36. `docs: add README skeleton with graph diagram; tag v0.1.0-happy-path`

## M5 — Resilience (the core)
- [x] 38. `feat(resilience): add retry with exponential backoff and jitter`
- [x] 39. `test(resilience): test retry counts and backoff using a fake clock`
- [x] 40. `feat(resilience): add per-agent timeout`
- [x] 41. `test(resilience): test timeout behavior`
- [x] 42. `feat(resilience): add fallback chain (smaller model → deterministic template)`
- [x] 43. `feat(fallbacks): add rule-based template generators per worker`
- [x] 44. `feat(resilience): add optional circuit breaker`
- [x] 45. `feat(graph): wrap all agent nodes in shared run_agent resilience wrapper`
- [x] 46. `feat(graph): implement graceful degradation and partial plans`
- [x] 47. `test(failure): test degraded-plan output and RunReport statuses`

## M6 — Fault injection (chaos)
- [x] 48. `feat(chaos): add ChaosLLMClient with timeout, exception and rate-limit faults`
- [x] 49. `feat(chaos): add invalid-JSON, schema-violation, empty and slow-response faults`
- [x] 50. `feat(chaos): add deterministic "fail first N attempts" mode and seeded random mode`
- [x] 51. `feat(chaos): load chaos config from YAML and CLI flag --chaos`
- [x] 52. `docs(examples): add chaos configs`
- [x] 53. `test(failure): add failure matrix (each worker × each fault type)`
- [x] 54. `test(failure): add multi-fault and all-workers-down scenarios`
- [x] 55. `test(failure): test planner failure produces clear non-silent error`
- [x] 56. `feat(scripts): add run_failure_matrix.py printing a status table from real runs`

## M7 — Observability
- [x] 57. `feat(observability): add per-run trace context and structured events (start, retry, fallback, degrade)`
- [x] 58. `feat(observability): write run report JSON to runs/ directory`
- [x] 59. `feat(observability): add optional LangSmith or OpenTelemetry tracing behind env flag`
- [x] 60. `test(observability): test log events for a failing run`
- [x] 61. `docs: add OBSERVABILITY.md with real log excerpts copied from actual runs`

## M8 — API, human approval, extras
- [x] 62. `feat(api): add FastAPI app with /health and POST /plan returning plan + RunReport`
- [x] 63. `test(api): add API tests including a failing-worker request`
- [x] 64. `feat(graph): add optional human approval step with checkpointing (interrupt/resume)`
- [x] 65. `test(graph): test approval, rejection and resume`
- [x] 66. `feat(scripts): add benchmark_parallel.py comparing parallel vs sequential wall time (measured only)`

## M9 — Docs, packaging, release
- [x] 67. `docs: write FAILURE_HANDLING.md (scenarios, policies, real example logs)`
- [x] 68. `docs: write ARCHITECTURE.md and finalize README with Mermaid diagrams`
- [x] 69. `docs: add README demo section (CLI output of a normal run and a chaos run)`
- [x] 70. `build: add Dockerfile and docker-compose`
- [ ] 71. `ci: add coverage threshold and failure-matrix job`
- [ ] 72. `docs: add COSTS.md and disclaimer section`
- [ ] 73. `chore(release): prepare v1.0.0 changelog`
