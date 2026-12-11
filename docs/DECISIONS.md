# Decisions

Short records of small implementation decisions. Format: context, decision, why.

## D-001 uv + hatchling src layout

- **Context:** The project needs a reproducible Python 3.12 environment and a clear package layout.
- **Decision:** Use `uv` for dependencies and running commands (`uv.lock` is committed), `hatchling` as build backend, and code under `src/coachcrew/`.
- **Why:** One tool covers venv, lock file and runs. The src layout stops tests from importing the working copy by accident.

## D-002 pydantic-settings for config

- **Context:** Settings come from environment variables and a local `.env` file, with types and validation.
- **Decision:** A single `Settings` class (`pydantic-settings`), created fresh by `get_settings()`. Secrets are `SecretStr`.
- **Why:** Invalid values fail at startup with a clear error. `SecretStr` keeps keys out of `repr` and logs. No global cache, so tests can pass their own values.

## D-003 structlog JSON logs with redaction

- **Context:** Runs must be traceable by `run_id`, and logs must never contain API keys or client notes.
- **Decision:** `structlog` writes one JSON object per line to stderr. A processor replaces the values of keys containing `api_key`, `token`, `secret`, `password` or `notes`.
- **Why:** JSON lines are easy to filter and parse. Redaction happens in one place, so each log call does not have to remember it.

## D-004 own small retry helper instead of tenacity

- **Context:** Retries with backoff are needed in M5 for LLM calls.
- **Decision:** Write a small retry helper in `resilience/retry.py` instead of using `tenacity`.
- **Why:** The helper is about 30 lines, takes an injectable `sleep` and random generator, so tests run without waiting. The owner can explain every line in an interview.

## D-005 work packages executed by small models

- **Context:** The repo is built step by step, with each work package (WP) run in a fresh session with minimal context.
- **Decision:** Planning lives in `docs/work-packages/` (rules, contracts, one file per WP). Each WP lists its commits, messages and done criteria.
- **Why:** Small, self-contained tasks are easy to review, and the contracts keep names and signatures consistent across sessions.

## D-006 Rules are pure functions returning violations

- **Context:** The evaluator checks every plan against fixed rules (training days vs. availability, limitations, nutrition ranges) and sends the problems back to the workers.
- **Decision:** Each rule is a pure function `check_*(plan, profile) -> list[RuleViolation]`. It never raises for a bad plan, it reports the problem. Nutrition bounds are passed in as a `NutritionRanges` model.
- **Why:** Pure functions are easy to test offline with small factories. Returning a list (not raising) lets one run report all problems at once, and the same list can be sent back to the workers as feedback.

## D-007 Repair-once strategy for invalid structured output

- **Context:** Models sometimes answer with text that is not JSON, or with JSON that does not match the expected schema. Agents need a validated Pydantic object.
- **Decision:** `complete_structured` makes one call and validates the answer. If the answer is invalid JSON or violates the schema, it sends exactly one repair request. The repair prompt contains the original prompt, the error and the invalid answer. An empty answer is not repaired. If the repair fails, its error is raised.
- **Why:** One repair fixes most format slips and costs at most one extra call. More retries would add cost and latency for the same kind of error. The call count is fixed and easy to test with `FakeLLMClient`.

## D-008 Plain httpx instead of provider SDKs

- **Context:** The optional API clients (Anthropic, OpenAI) need one HTTP call each, plus error mapping and retry-after handling.
- **Decision:** Call both HTTP APIs directly with `httpx.AsyncClient`. Errors are mapped to the CoachCrew error taxonomy in one place per client. The API key is sent only in a header and never appears in error messages.
- **Why:** No provider SDK dependencies, one uniform error mapping, and tests run offline with `httpx.MockTransport`. The code is short enough for the owner to explain every line.

## D-009 Free-text notes stay out of LLM prompts

- **Context:** `ClientProfile.notes` is free text and may contain personal details. Agents build prompts from the profile.
- **Decision:** `profile_summary` lists all profile fields except `notes`. The planner and workers never send `notes` to the LLM in this demo.
- **Why:** Less personal data leaves the process, and the prompt stays short and predictable. Notes can be added later as an explicit opt-in if a use case needs them.

## D-010 LLM judge is advisory only

- **Context:** The optional LLM judge scores soft criteria (coherence, progression over 4 weeks, clarity) that the deterministic rules cannot check.
- **Decision:** `run_llm_judge` returns a `JudgeResult` (score 0..10 and comments). The evaluator stores it in the verdict, but the score never changes the decision and never triggers a revision. Only the rules decide.
- **Why:** A model score is not reliable enough to block or revise a plan. Keeping the rules as the only gate makes the outcome reproducible and easy to explain.

## D-011 Targeted revision via Send to the responsible worker only

- **Context:** When the evaluator finds a rule violation, only one section is usually wrong. Re-running all three workers would cost LLM calls and could change sections that were already valid.
- **Decision:** The evaluator returns feedback per section. The router sends a `Send` packet only to the workers named in that feedback, with the feedback in their input. Sections without feedback keep their previous result. At most 2 revision rounds (setting `max_revision_rounds`, default 2), then the plan is accepted with warnings.
- **Why:** Fewer LLM calls, valid sections stay stable, and the report shows exactly which section was revised and how often.

## D-012 Timeout is applied per attempt, inside the retry loop

- **Context:** A provider can hang. A timeout around the whole retry loop would cut the remaining attempts short, while no timeout would let one hanging call block the run.
- **Decision:** `with_timeout` wraps each single LLM call. The retry loop wraps that timed call, so every attempt gets its own time limit. A timed-out call raises `LLMTimeoutError`, which is retryable.
- **Why:** A slow first attempt does not use up the budget of the later attempts, and each timeout is logged as one attempt. The behavior is easy to test with a short timeout (0.05 s) and a fake sleep.

## D-013 Planner is required, workers degrade, failed revisions keep the old section

- **Context:** After all LLM levels and the template have failed, the run must still say clearly what happened. Without a plan there is nothing to return, but one failed section should not hide the other two.
- **Decision:** The planner is required: if all its levels fail, the run ends with `success=false` and an explicit `error`. Workers are degradable: a section comes from the template (`template`) or is missing (`unavailable`), the plan is marked `degraded` with a warning, and the other sections are still returned. If a worker fails completely during a revision round, the earlier result of that section is kept and the plan gets a warning. `RunReport.degraded` is true when the plan is degraded or a worker ended as DEGRADED, FAILED or TIMED_OUT.
- **Why:** The owner can explain each outcome in one sentence, and a partial plan is still useful. A revision that fails never replaces a valid section with nothing.

## D-014 One JSON file per run in runs/, without the profile

- **Context:** A failed or degraded run is hard to explain from the console output alone. The owner needs the plan and the report of a run after the fact, without a database.
- **Decision:** Each CLI run writes `runs/<UTC timestamp>_<run_id>.json` with the plan and the report (`--no-save` turns it off). The file never contains the client profile, so `notes` cannot end up on disk through this path. The run_id is sanitized before it becomes part of the file name.
- **Why:** One file per run is easy to read, diff and attach to a bug report. No extra dependency or storage is needed, and the `runs/` folder is git-ignored.

## D-015 LangSmith tracing is an optional extra, switched on by environment variables

- **Context:** The owner may want to see every LLM call of a run in a trace viewer. Tracing must not be required to run the project, and tests must stay offline.
- **Decision:** `langsmith` is an optional extra named `tracing` (`uv sync --extra tracing`). `configure_tracing(settings)` is off by default. It sets `LANGSMITH_TRACING` and `LANGSMITH_API_KEY` only when the flag and a non-empty key are both present, and it logs a warning when the key is missing. The key is never logged. LangGraph picks up the variables by itself.
- **Why:** No code path changes, the default install stays small, and the behavior is testable with `monkeypatch` alone.

## D-016 Human approval uses LangGraph interrupt() with an in-memory checkpointer

- **Context:** The owner (trainer) must see a finished plan before it is released. The run has to pause, wait for an answer that may come much later, and resume without re-running the LLM calls.
- **Decision:** With `build_graph(..., with_approval=True, checkpointer=...)` the evaluator's END branch goes to an `approval` node. That node calls `interrupt()` with the plan and verdict. `resume_pipeline` answers with `Command(resume=...)` and validates the answer as `ApprovalDecision`. Approved keeps the plan; rejected sets `error="plan rejected by reviewer: <comment>"`. `RunReport.approved` records the answer (`None` when no approval step ran). A missing checkpointer raises `ValueError`. Installed versions: langgraph 1.3.2, langgraph-checkpoint 4.3.2.
- **Why:** `interrupt()` is the supported pause point of LangGraph. The state is saved per `thread_id`, so two reviews stay independent. The CLI uses `InMemorySaver`, so nothing is written to disk. Resuming an unknown or already finished thread raises `ValueError` instead of starting a new run.
- **Known noise:** LangGraph 1.3 prints "Deserializing unregistered type" warnings when it reads our Pydantic models back from the checkpoint. The default serializer allows them. Setting `LANGGRAPH_STRICT_MSGPACK=true` would block them, so the warnings stay for now.
- **Limit:** `started_at` in the report of a resumed run is the time of the resume call, not of the first run.

## D-017 Parallel benchmark uses simulated latency and records the machine

- **Context:** The owner wants to know whether running the three workers in parallel saves wall time. Without a real model, any number must be clearly marked as simulated and must come from a script in this repo.
- **Decision:** `scripts/benchmark_parallel.py` runs the real graph and a sequential run of the same LLM calls (planner, then the three workers). The FakeLLM sleeps for `--latency` seconds per call (default 0.2 s, 5 runs). The Markdown output in `results/benchmark_parallel.md` lists the platform, CPU count, Python version, UTC date, git commit, latency, runs and the median of each variant, and it ends with "Simulated latency (FakeLLM), not a real model." The file is generated and committed exactly as the script wrote it.
- **Why:** The parallel gain follows from the latency model, so the result shows how the graph overlaps calls, not how fast a real model is. Recording the machine and commit keeps the numbers traceable.

## D-018 Coverage floor 85 percent, failure matrix as its own CI job

- **Context:** The release needs a visible quality gate. Coverage must not hide behind the fast local test run, and the failure matrix should be a visible artifact, not only a test that passes.
- **Decision:** On 2026-12-11 `uv run pytest --cov=coachcrew` measured 97.4 percent line coverage (1839 statements, 48 missed). The floor is set to 85 percent: the measured value rounded down to a multiple of 5 is 95, and the CI rule caps the floor at 85. The threshold is passed in the CI test step (`--cov-fail-under=85`), not in `addopts`, so local runs stay fast. The `failure-matrix` CI job needs `checks`, runs `tests/failure` and `scripts/run_failure_matrix.py`, and uploads `failure_matrix.md` as an artifact. `make coverage` shows the missing lines.
- **Why:** A floor below the measured value catches real regressions without blocking small refactors. The failure matrix runs on the fake provider only, so it costs nothing and needs no secrets.
