# WP16b — Observability follow-ups (no new ROADMAP item; fix commits)

Review findings from WP16. Read `src/coachcrew/observability/events.py`, `graph/nodes.py`, `resilience/runner.py`, `llm/chaos.py`,
`observability/tracing.py`, `observability/report_writer.py`, `tests/unit/test_report_writer.py`, `tests/failure/test_planner_failure.py`,
`docs/OBSERVABILITY.md`.

## Commit 1 — `fix(observability): log each agent event exactly once`
- The planner logs `agent_succeeded` twice per run (runner and graph node). Remove the duplicate in the graph node path that uses
  `run_agent` (runner is the single source of agent events). Add a test asserting exactly one `agent_succeeded` per agent in a happy run.
- Update the note in `docs/OBSERVABILITY.md` that documented the quirk.

## Commit 2 — `refactor(observability): route chaos and tracing events through log_event`
- Add `tracing_disabled` to the known event list in CONTRACTS-compatible way (events.py + docs/OBSERVABILITY.md event table);
  `llm/chaos.py` and `observability/tracing.py` use `log_event`. Tests stay green.

## Commit 3 — `test(observability): assert run reports never contain profile notes`
- `tests/unit/test_report_writer.py`: run the real pipeline (fake provider) with `notes="SECRET-NOTE-123"`, write the report to tmp_path,
  assert the string is absent from the file.
- `tests/failure/test_planner_failure.py`: the CLI test must use `RUNS_DIR` = tmp_path (monkeypatch env) so no files land in the repo.

Done when: 3 commits, checks green.
