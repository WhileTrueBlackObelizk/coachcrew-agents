# Chaos configs

Each YAML file is a fault-injection scenario for `coachcrew plan PROFILE --chaos FILE`.
The scenarios use `hang_seconds: 5`. With the default agent timeout of 30 seconds, a timeout
fault would make the demo slow, so for these runs set `AGENT_TIMEOUT_SECONDS=2`.

| File | Scenario | Expected behavior |
|---|---|---|
| `timeout_nutrition.yaml` | Nutrition times out once, then answers | The retry succeeds; nutrition is `retried_ok` and comes from the primary model |
| `nutrition_down.yaml` | Nutrition times out on every model | Nutrition falls back to the template; the plan is degraded but still delivered |
| `flaky_all.yaml` | All workers fail at random, reproducible by the seed | Mixed outcomes per section; the run still delivers a plan |
| `invalid_json_training.yaml` | Training returns broken JSON once | The repair call fixes the answer; training is `ok` |
| `planner_down.yaml` | Planner crashes on every model | The run fails with a "planner failed" error; no worker is called |
| `all_workers_down.yaml` | Every worker crashes on every model | All three sections come from templates; the plan is degraded but delivered |
