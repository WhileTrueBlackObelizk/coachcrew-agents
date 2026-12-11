# Work packages

The repo is built in small, self-contained **work packages (WP)**. A large model planned them;
each WP is executed by a small model in a **fresh session** with minimal context.
One WP = a few commits = roughly one ROADMAP block.

| WP | Milestone | ROADMAP items | Topic |
|---|---|---|---|
| [WP01](WP01.md) | M0 | 2, 3, 4 | pyproject, tooling, CI |
| [WP02](WP02.md) | M0 | 5, 6, 7 | config, logging, decision/learning docs |
| [WP03](WP03.md) | M1 | 8, 9, 10, 11 | domain models + example profiles |
| [WP04](WP04.md) | M1 | 12, 13, 14, 15 | deterministic rules |
| [WP05](WP05.md) | M2 | 37, 16, 17, 20, 21 | errors, LLMClient, FakeLLM, structured output |
| [WP06](WP06.md) | M2 | 18, 19 | Ollama + API clients, provider factory |
| [WP07](WP07.md) | M3 | 22, 23, 24, 25 | planner + 3 workers |
| [WP08](WP08.md) | M3 | 26, 27, 28, 29 | aggregator, evaluator, judge, node tests |
| [WP09](WP09.md) | M4 | 30, 31, 32 | graph state, graph, revision loop |
| [WP10](WP10.md) | M4 | 33, 34, 35, 36 | Mermaid, CLI, integration tests, README, tag |
| [WP11](WP11.md) | M5 | 38, 39, 40, 41 | retry + timeout |
| [WP12](WP12.md) | M5 | 42, 43, 44 | fallback chain, templates, circuit breaker |
| [WP13](WP13.md) | M5 | 45, 46, 47 | run_agent wrapper, degradation |
| [WP14](WP14.md) | M6 | 48, 49, 50, 51 | ChaosLLMClient, YAML, --chaos |
| [WP15](WP15.md) | M6 | 52, 53, 54, 55, 56 | chaos configs, failure matrix |
| [WP16](WP16.md) | M7 | 57, 58, 59, 60, 61 | observability |
| [WP17](WP17.md) | M8 | 62, 63 | FastAPI |
| [WP18](WP18.md) | M8 | 64, 65, 66 | human approval, benchmark |
| [WP19](WP19.md) | M9 | 67, 68, 69 | FAILURE_HANDLING, ARCHITECTURE, README demo |
| [WP20](WP20.md) | M9 | 70, 71, 72, 73 | Docker, CI coverage, COSTS, v1.0.0 |

## Rules for every executor (read fully)

1. **Context budget.** Read only: this file, [CONTRACTS.md](CONTRACTS.md), your own `WPxx.md`, and the
   source files your WP names or that you must change. Do not read other WP files. Do not dump large files.
2. **Working directory:** `/home/user/coachcrew-agents`. Use `uv` for everything (`uv add`, `uv run ...`).
   Python 3.12.
3. **Contracts are fixed.** Names, fields and signatures in CONTRACTS.md must be implemented exactly.
   You may add private helpers. If a contract is impossible, stop and report instead of improvising.
4. **One commit per listed step**, in the listed order, with exactly the listed message (Conventional
   Commits, English). Every commit message ends with a blank line and these two trailer lines:
   ```
   Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>
   Claude-Session: https://claude.ai/code/session_012JiDVSvKLHxGmAvN6omrNW
   ```
   Use `git commit -F <file>` or a heredoc so the trailers are preserved.
5. **Checks before EVERY commit** (from WP01 on), all must be green:
   ```
   uv run ruff format . && uv run ruff check . && uv run mypy && uv run pytest -q
   ```
   Never commit red checks. Never skip, xfail or delete tests to get green.
6. **Tick the ROADMAP item** (`- [ ]` → `- [x]` in `ROADMAP.md`) in the same commit that completes it.
7. **Tests are offline.** No network, no real LLM, no paid API. Use `FakeLLMClient`, `httpx.MockTransport`
   and injectable `sleep`/clock functions. Tests must run fast (< 1 s each; use tiny timeouts like 0.05 s).
8. **No secrets, no personal data, no invented numbers.** Never write a measured-looking number into docs
   unless a script in this repo produced it in this session; otherwise write `TBD (not measured yet)`.
9. **Learner-friendly code:** small modules, type hints everywhere (mypy strict on `src/`), short
   docstrings, simple control flow. The owner must be able to explain every line in an interview.
10. **Docs to maintain:** small implementation decisions → one short entry in `docs/DECISIONS.md`.
    At the end of each milestone (the WP says when), add 3–5 bullets in **German** to
    `docs/LEARNING_NOTES.md` explaining in plain language what was built and why.
11. **Library APIs:** if LangGraph/FastAPI/etc. differ from what you expect, read the installed source in
    `.venv/lib/python3.12/site-packages/...` and adapt. Do not guess.
12. **Work directly on `main` (no branches). Do not push and do not touch git remotes.** Local tags only when your WP says so. Never rewrite history.
13. **Final report** (your last message, max ~20 lines): `git log --oneline` of your commits, result of the
    final check run, and any deviation from the WP or open problem.
