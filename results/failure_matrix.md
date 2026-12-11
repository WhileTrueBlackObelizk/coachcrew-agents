# Failure matrix

- Date: 2026-12-11 19:32:04 UTC
- Git commit: d437ee2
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
