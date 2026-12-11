# Costs

This project does not publish prices. Hosted model prices change often, so check the current pricing page of
your provider (Anthropic, OpenAI, or your own hardware for Ollama) before you run anything at scale.

The default provider is `fake`: it makes no LLM calls at all. Real calls only happen when you set
`LLM_PROVIDER=ollama`, `anthropic` or `openai` in `.env`.

## Calls per run

One run makes these kinds of LLM requests:

- 1 planner call
- 3 worker calls (training, nutrition, recovery)
- evaluator judge calls, only if `LLM_JUDGE_ENABLED=true` (the rule-based evaluator makes no LLM call)
- revision rounds: at most 2 × the number of affected workers per run (`MAX_REVISION_ROUNDS` caps the rounds)
- retries: each agent call makes up to `max_attempts = MAX_RETRIES + 1` attempts
- repair calls: the structured-output helper sends at most one repair request after an invalid answer
- fallback calls: when the primary model fails, the fallback model (`FALLBACK_LLM_MODEL`) gets the same attempts

A normal run without retries, revisions or judge is therefore about 4 calls (planner + 3 workers).

## Reading a run report

Every saved run (`runs/<UTC timestamp>_<run_id>.json`, unless `--no-save`) contains the numbers you need:

- `llm_calls`: the sum of the `attempts` of all agents, i.e. every attempt that was actually made
- `agents.<name>.attempts`: attempts of one agent, including retries and fallback attempts
- `agents.<name>.fallback_level`: which level produced the result (primary model, fallback model or template)
- `revision_rounds`: how many revision rounds ran

Compare `llm_calls` with the formula above to see where the calls went.

## Worst case with the default settings

The worst case is a formula, not a price. For one agent call:

```
max requests per agent call = max_attempts × levels × repair_factor
                            = (MAX_RETRIES + 1) × 2 × 2
```

With the defaults (`MAX_RETRIES=2`, two model levels, repair factor 2) that is 3 × 2 × 2 = 12 requests per agent call.
A run has at most 1 planner call, 3 worker calls and 2 × 3 revision worker calls, so the upper bound for one run
is (1 + 3 + 6) × 12 = 120 requests, plus the judge calls if they are enabled. Multiply by your provider's price per
request to get a cost estimate. This bound is not a measurement; real runs usually make far fewer calls.

## Cost levers

- **Ollama** runs the model on your own machine, so there are no per-request fees (you pay for hardware and power).
- **FakeLLM** (the default provider, and the test suite) makes no calls and costs nothing.
- **A small model for workers** (`LLM_MODEL` or `FALLBACK_LLM_MODEL`) lowers the price per request.
- **Caps**: `MAX_RETRIES`, `MAX_REVISION_ROUNDS` and `LLM_JUDGE_ENABLED=false` limit the number of calls per run.
- **Chaos tests never use real APIs.** `CHAOS_ENABLED` only injects faults into the client you configured. The
  chaos scenarios and the failure matrix run on the fake provider.
