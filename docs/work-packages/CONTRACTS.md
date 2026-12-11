# Shared contracts

Fixed names and signatures that several work packages depend on. Implement exactly; private helpers are fine.
Package root: `src/coachcrew/`. All models are Pydantic v2 `BaseModel`s with `model_config = ConfigDict(extra="forbid")`
unless stated otherwise. Worker/section names are always the strings `"training"`, `"nutrition"`, `"recovery"`.

## Config — `config.py` (WP02)

```python
class Settings(BaseSettings):            # pydantic-settings, env_file=".env", extra="ignore"
    llm_provider: Literal["fake", "ollama", "anthropic", "openai"] = "fake"
    llm_model: str = "llama3.2:3b"
    fallback_llm_model: str = "llama3.2:1b"
    ollama_base_url: str = "http://localhost:11434"
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    chaos_enabled: bool = False
    chaos_config: str | None = None        # path to YAML
    agent_timeout_seconds: float = 30.0
    max_retries: int = 2                   # retries AFTER the first attempt -> max_attempts = max_retries + 1
    max_revision_rounds: int = 2
    llm_judge_enabled: bool = False
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    log_level: str = "INFO"
    runs_dir: str = "runs"

def get_settings() -> Settings: ...       # new instance each call (no global cache; tests pass overrides)
```

## Logging — `logging_setup.py` (WP02)

```python
def configure_logging(level: str = "INFO", *, json: bool = True) -> None
def get_logger(name: str = "coachcrew") -> structlog.stdlib.BoundLogger
def bind_run_id(run_id: str) -> None      # structlog.contextvars.bind_contextvars(run_id=...)
def clear_run_context() -> None
```
Events are logged as `logger.info("<event>", agent=..., attempt=..., ...)`. Event names used across the repo:
`run_started, run_finished, agent_started, agent_succeeded, agent_retry, agent_timeout, agent_failed,
fallback_used, agent_degraded, circuit_open, evaluator_verdict, revision_requested, chaos_fault_injected`.
Never log `ClientProfile.notes` or any API key.

## Models — `models/` (WP03)

`models/profile.py`
```python
Goal = Literal["fat_loss", "muscle_gain", "endurance", "general_fitness"]
FitnessLevel = Literal["beginner", "intermediate", "advanced"]
class ClientProfile(BaseModel):
    client_id: str                  # min_length=1, pseudonym only
    age: int                        # 16..90
    sex: Literal["female", "male", "other"] | None = None
    weight_kg: float                # 30..250
    height_cm: float                # 120..230
    goal: Goal
    fitness_level: FitnessLevel
    available_days: int             # 1..7 training days per week
    session_minutes: int = 60       # 20..180
    equipment: list[str] = []       # e.g. "dumbbells", "barbell", "bodyweight", "resistance_bands"
    limitations: list[str] = []     # known keys: "knee", "lower_back", "shoulder"
    dietary_preferences: list[str] = []  # known keys: "vegetarian", "vegan", "lactose_free", "gluten_free"
    notes: str = ""                 # free text; sensitive: NEVER log it
```

`models/plan.py`
```python
Section = Literal["training", "nutrition", "recovery"]
SECTIONS: tuple[Section, ...] = ("training", "nutrition", "recovery")
SectionSource = Literal["llm", "fallback_model", "template", "unavailable"]

class Exercise(BaseModel): name: str; sets: int (1..10); reps: str; rest_seconds: int (0..600); tags: list[str] = []
   # tags used by rules: "knee_load_high", "spine_load_high", "overhead"
class TrainingDay(BaseModel): day: int (1..7); is_rest_day: bool; focus: str = ""; exercises: list[Exercise] = []
class TrainingWeek(BaseModel): week: int (1..4); days: list[TrainingDay]
class TrainingPlan(BaseModel): weeks: list[TrainingWeek]; notes: str = ""

class Meal(BaseModel): name: str; description: str = ""; kcal: int (0..3000); protein_g: float; carbs_g: float; fat_g: float; tags: list[str] = []
   # tags used by rules: "meat", "fish", "dairy", "egg", "gluten"
class NutritionPlan(BaseModel): daily_kcal_target: int; protein_g: float; carbs_g: float; fat_g: float; sample_meals: list[Meal]; notes: str = ""

class MobilityRoutine(BaseModel): name: str; minutes: int (1..90); focus_areas: list[str] = []
class RecoveryPlan(BaseModel): rest_days_per_week: int (0..7); sleep_hours_target: float (5..12); mobility_routines: list[MobilityRoutine]; deload_week: int | None = None; notes: str = ""

class FullPlan(BaseModel):
    client_id: str
    training: TrainingPlan | None = None
    nutrition: NutritionPlan | None = None
    recovery: RecoveryPlan | None = None
    section_sources: dict[str, SectionSource] = {}
    degraded: bool = False
    warnings: list[str] = []
```

`models/planner.py`
```python
class WorkerTask(BaseModel): instructions: str; constraints: list[str] = []
class PlannerOutput(BaseModel):
    tasks: dict[str, WorkerTask]          # keys: "training", "nutrition", "recovery"
    global_constraints: list[str] = []
```

`models/verdict.py`
```python
class RuleViolation(BaseModel): rule_id: str; section: Section; message: str; severity: Literal["error", "warning"] = "error"
Decision = Literal["accepted", "revise", "accepted_with_warnings"]
class JudgeResult(BaseModel): score: float (0..10); comments: list[str] = []
class EvaluatorVerdict(BaseModel):
    decision: Decision
    round: int = 0
    violations: list[RuleViolation] = []
    feedback: dict[str, str] = {}         # section -> feedback text, only for sections with error violations
    judge: JudgeResult | None = None
```

`models/run_report.py`
```python
class AgentStatus(StrEnum): OK="ok"; RETRIED_OK="retried_ok"; FALLBACK_USED="fallback_used"; DEGRADED="degraded"; FAILED="failed"; TIMED_OUT="timed_out"
FallbackLevel = Literal["none", "fallback_model", "template"]
class AgentRecord(BaseModel):
    agent: str
    status: AgentStatus
    attempts: int = 0                     # total LLM attempts incl. fallback model attempts
    duration_ms: float = 0.0
    errors: list[str] = []                # sanitized: "<ErrorClass>: <short message>", max 200 chars, no profile text
    fallback_level: FallbackLevel = "none"
class RunReport(BaseModel):
    run_id: str
    started_at: datetime
    finished_at: datetime | None = None
    success: bool = False
    degraded: bool = False
    error: str | None = None
    agents: dict[str, AgentRecord] = {}   # key = agent name ("planner", "training", ..., "evaluator")
    revision_rounds: int = 0
    verdict: EvaluatorVerdict | None = None
    llm_calls: int = 0
```

## Rules — `rules/` (WP04)

```python
# rules/training_rules.py
def check_training(plan: TrainingPlan, profile: ClientProfile) -> list[RuleViolation]
# rule_ids: "training.week_count" (must be 4 weeks), "training.days_per_week" (each week exactly 7 days, day 1..7 unique),
# "training.too_many_days" (non-rest days > profile.available_days), "training.no_rest_day" (no rest day in a week),
# "training.empty_session" (non-rest day without exercises), "training.volume" (total sets per day > 40 -> error)

# rules/safety_rules.py
LIMITATION_EXCLUDED_TAGS: dict[str, set[str]] = {"knee": {"knee_load_high"}, "lower_back": {"spine_load_high"}, "shoulder": {"overhead"}}
def check_limitations(plan: TrainingPlan, profile: ClientProfile) -> list[RuleViolation]   # rule_id "safety.excluded_exercise"

# rules/nutrition_rules.py
class NutritionRanges(BaseModel): min_kcal: int = 1200; max_kcal: int = 4500; min_protein_g_per_kg: float = 0.8; max_protein_g_per_kg: float = 2.5; macro_tolerance: float = 0.10
DIET_EXCLUDED_TAGS: dict[str, set[str]] = {"vegetarian": {"meat", "fish"}, "vegan": {"meat", "fish", "dairy", "egg"}, "lactose_free": {"dairy"}, "gluten_free": {"gluten"}}
def check_nutrition(plan: NutritionPlan, profile: ClientProfile, ranges: NutritionRanges | None = None) -> list[RuleViolation]
# rule_ids: "nutrition.kcal_range", "nutrition.protein_range", "nutrition.macro_consistency"
# (4*protein + 4*carbs + 9*fat within ±tolerance of daily_kcal_target), "nutrition.diet_conflict", "nutrition.no_meals"

# rules/__init__.py
def check_plan(plan: FullPlan, profile: ClientProfile, ranges: NutritionRanges | None = None) -> list[RuleViolation]
# runs all checks on the sections that are not None; recovery: "recovery.rest_days" (warning if rest_days_per_week < 1)
```

## Errors — `resilience/errors.py` (WP05)

```python
class CoachCrewError(Exception): retryable: ClassVar[bool] = False
class LLMError(CoachCrewError)                       # generic provider error, retryable=True
class LLMConnectionError(LLMError)                    # retryable=True
class RateLimitError(LLMError)                        # retryable=True, attr retry_after: float | None
class LLMTimeoutError(LLMError)                       # retryable=True (also raised by with_timeout)
class InvalidOutputError(CoachCrewError)              # not JSON; retryable=True
class SchemaValidationError(InvalidOutputError)       # JSON but violates schema; retryable=True
class EmptyOutputError(InvalidOutputError)            # retryable=True
class ConfigurationError(CoachCrewError)              # retryable=False
class CircuitOpenError(CoachCrewError)                # retryable=False
class AgentFailedError(CoachCrewError)                # all strategies failed; attr agent: str
class PlannerFailedError(AgentFailedError)            # required agent failed -> run fails
def is_retryable(exc: BaseException) -> bool          # True for CoachCrewError with retryable=True, False otherwise
def sanitize_error(exc: BaseException, max_len: int = 200) -> str   # "<ClassName>: <first line of message>" truncated
```

## LLM layer — `llm/` (WP05, WP06, WP14)

```python
# llm/base.py
class LLMRequest(BaseModel): agent: str; system: str; prompt: str; model: str | None = None; temperature: float = 0.2; attempt: int = 1; profile: ClientProfile | None = None  # only read by the fake demo provider; agents pass it without notes
class LLMResponse(BaseModel): text: str; model: str; input_tokens: int | None = None; output_tokens: int | None = None; latency_ms: float = 0.0
class LLMClient(Protocol):
    name: str
    async def complete(self, request: LLMRequest) -> LLMResponse: ...

# llm/fake_client.py
ScriptItem = str | Exception
class FakeLLMClient:                     # implements LLMClient, name="fake"
    def __init__(self, scripts: dict[str, list[ScriptItem]] | None = None,
                 default: Callable[[LLMRequest], str] | None = None, latency_s: float = 0.0) -> None
    calls: list[LLMRequest]              # every request received, in order
    # complete(): pops the next item of scripts[request.agent]; the last item repeats when the list is exhausted;
    # Exception items are raised; if the agent has no script, uses default(request); if no default -> ConfigurationError.

# llm/structured.py
T = TypeVar("T", bound=BaseModel)
def extract_json(text: str) -> str                    # strips ```json fences / surrounding prose; raises InvalidOutputError/EmptyOutputError
async def complete_structured(client: LLMClient, request: LLMRequest, schema: type[T]) -> tuple[T, LLMResponse]
# 1 call; on InvalidOutputError/SchemaValidationError: exactly ONE repair call (same agent, prompt includes the error
# and the bad output); if the repair also fails -> raise the last error. Empty output -> EmptyOutputError (no repair).

# llm/ollama_client.py   class OllamaClient(base_url: str, model: str, http: httpx.AsyncClient | None = None)  name="ollama"
# llm/api_client.py      class AnthropicClient(api_key: str, model: str, http=None) name="anthropic";
#                        class OpenAIClient(api_key: str, model: str, http=None) name="openai"
#   HTTP 429 -> RateLimitError, 5xx/connect errors -> LLMConnectionError, httpx timeout -> LLMTimeoutError, other 4xx -> LLMError
# llm/factory.py
def create_llm_client(settings: Settings, *, fallback: bool = False) -> LLMClient   # fallback=True uses fallback_llm_model

# llm/chaos.py (WP14)
FaultType = Literal["timeout", "exception", "rate_limit", "invalid_json", "schema_violation", "empty", "slow"]
class AgentChaos(BaseModel): fault: FaultType; probability: float = 1.0; fail_first_n: int | None = None; delay_seconds: float = 2.0
class ChaosConfig(BaseModel): enabled: bool = True; seed: int = 42; hang_seconds: float = 3600.0; apply_to_fallback: bool = False; agents: dict[str, AgentChaos] = {}
def load_chaos_config(path: str | Path) -> ChaosConfig
class ChaosLLMClient:                    # decorator around any LLMClient, name=f"chaos({inner.name})"
    def __init__(self, inner: LLMClient, config: ChaosConfig) -> None
    injected: list[tuple[str, int, FaultType]]   # (agent, call_number, fault) log of injected faults
```

## Resilience — `resilience/` (WP11, WP12, WP13)

```python
# resilience/retry.py
class RetryPolicy(BaseModel): max_attempts: int = 3; base_delay: float = 0.5; max_delay: float = 8.0; jitter: float = 0.1
def compute_backoff(attempt: int, policy: RetryPolicy, rng: random.Random) -> float
#   base = min(max_delay, base_delay * 2 ** (attempt - 1)); return base + rng.uniform(0, base * jitter)
SleepFn = Callable[[float], Awaitable[None]]
async def retry_async(fn: Callable[[int], Awaitable[T]], policy: RetryPolicy, *, sleep: SleepFn = asyncio.sleep,
                      rng: random.Random | None = None,
                      on_retry: Callable[[int, BaseException, float], None] | None = None) -> tuple[T, int]
#   calls fn(attempt) for attempt = 1..max_attempts; returns (result, attempts_used);
#   non-retryable error -> raised immediately; exhausted -> raises RetryExhaustedError
class RetryExhaustedError(CoachCrewError): attempts: int; last_error: BaseException   # retryable=False

# resilience/timeout.py
async def with_timeout(awaitable: Awaitable[T], seconds: float, *, agent: str = "") -> T   # raises LLMTimeoutError

# resilience/fallback.py
FallbackLevelName = Literal["primary", "fallback_model", "template"]
@dataclass class FallbackStep(Generic[T]): level: FallbackLevelName; run: Callable[[], Awaitable[T]]
@dataclass class FallbackResult(Generic[T]): value: T; level: FallbackLevelName; errors: list[BaseException]
async def run_fallback_chain(steps: list[FallbackStep[T]]) -> FallbackResult[T]   # all fail -> AgentFailedError

# resilience/circuit_breaker.py
class CircuitBreaker: __init__(failure_threshold: int = 3, reset_timeout: float = 30.0, clock: Callable[[], float] = time.monotonic)
    state: Literal["closed", "open", "half_open"]; def allow(self) -> bool; def record_success(self) -> None; def record_failure(self) -> None

# resilience/runner.py (WP13)
@dataclass class AgentRuntime:
    primary_llm: LLMClient; fallback_llm: LLMClient | None; retry_policy: RetryPolicy; timeout_seconds: float
    sleep: SleepFn = asyncio.sleep; rng: random.Random = field(default_factory=lambda: random.Random(0))
    breakers: dict[str, CircuitBreaker] = field(default_factory=dict); use_circuit_breaker: bool = False
@dataclass class AgentOutcome(Generic[T]): value: T | None; record: AgentRecord; source: SectionSource
async def run_agent(name: str, call: Callable[[LLMClient], Awaitable[T]], runtime: AgentRuntime, *,
                    template: Callable[[], T] | None = None) -> AgentOutcome[T]
# order: primary_llm with timeout+retry -> fallback_llm with timeout+retry (if set) -> template (if given) -> failure.
# status: primary ok on attempt 1 -> OK; primary after retries -> RETRIED_OK; fallback model -> FALLBACK_USED;
# template -> DEGRADED (fallback_level="template", source="template");
# nothing worked -> TIMED_OUT if the last error was LLMTimeoutError else FAILED, value=None, source="unavailable".
# Never raises for agent errors (returns the outcome); the caller decides (planner failure -> PlannerFailedError).
```

## Fallback templates — `fallbacks/` (WP12)

```python
def training_template(profile: ClientProfile) -> TrainingPlan      # fallbacks/training_template.py
def nutrition_template(profile: ClientProfile) -> NutritionPlan    # fallbacks/nutrition_template.py
def recovery_template(profile: ClientProfile) -> RecoveryPlan      # fallbacks/recovery_template.py
TEMPLATES: dict[str, Callable[[ClientProfile], BaseModel]]          # fallbacks/__init__.py, keyed by section
```
Templates are deterministic, rule-compliant for every valid profile (`check_*` returns no error violations).

## Agents — `agents/` (WP07, WP08)

```python
async def run_planner(llm: LLMClient, profile: ClientProfile, *, attempt: int = 1) -> PlannerOutput
async def run_training_worker(llm: LLMClient, profile: ClientProfile, task: WorkerTask, feedback: str | None = None, *, attempt: int = 1) -> TrainingPlan
async def run_nutrition_worker(llm, profile, task, feedback=None, *, attempt=1) -> NutritionPlan
async def run_recovery_worker(llm, profile, task, feedback=None, *, attempt=1) -> RecoveryPlan
# LLMRequest.agent is exactly "planner" | "training" | "nutrition" | "recovery" | "judge".
# Prompts must never include profile.notes verbatim in logs (prompts themselves may include it).
def aggregate(client_id: str, results: dict[str, WorkerResult]) -> FullPlan          # agents/aggregator.py
def evaluate(plan: FullPlan, profile: ClientProfile, round: int, max_rounds: int,
             ranges: NutritionRanges | None = None, judge: JudgeResult | None = None) -> EvaluatorVerdict  # agents/evaluator.py
# decision: no error violations -> "accepted"; errors and round < max_rounds -> "revise"; errors at cap -> "accepted_with_warnings".
# Sections that are None/template/unavailable are not sent back for revision.
async def run_llm_judge(llm: LLMClient, plan: FullPlan) -> JudgeResult                 # agents/judge.py
```
`WorkerResult` lives in `models/plan.py`:
```python
class WorkerResult(BaseModel): section: Section; source: SectionSource; training: TrainingPlan | None = None; nutrition: NutritionPlan | None = None; recovery: RecoveryPlan | None = None
```

## Graph — `graph/` (WP09, WP10, WP13, WP18)

```python
# graph/state.py
class GraphState(TypedDict, total=False):
    run_id: str
    profile: ClientProfile
    planner_output: PlannerOutput | None
    worker_results: Annotated[dict[str, WorkerResult], merge_dicts]
    agent_records: Annotated[dict[str, AgentRecord], merge_records]
    plan: FullPlan | None
    verdict: EvaluatorVerdict | None
    revision_round: int
    pending_feedback: dict[str, str]     # section -> feedback for the next revision round
    error: str | None
def merge_dicts(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]
def merge_records(left, right) -> dict[str, AgentRecord]   # same key: attempts and duration are summed, latest status wins, errors concatenated

# graph/deps.py
@dataclass class GraphDeps: runtime: AgentRuntime | None; llm: LLMClient; settings: Settings; judge_llm: LLMClient | None = None
# (WP09 uses deps.llm directly; WP13 switches nodes to run_agent(deps.runtime))

# graph/build.py
def build_graph(deps: GraphDeps, *, with_approval: bool = False, checkpointer: Any | None = None) -> CompiledStateGraph
# nodes: "planner", "training", "nutrition", "recovery", "aggregator", "evaluator" (+ "approval" if with_approval)

# graph/run.py
class PipelineResult(BaseModel): plan: FullPlan | None; report: RunReport
async def run_pipeline(profile: ClientProfile, deps: GraphDeps, *, run_id: str | None = None) -> PipelineResult
def build_deps(settings: Settings, *, chaos: ChaosConfig | None = None) -> GraphDeps   # graph/deps.py (WP10; WP13/WP14 extend)

# graph/visualize.py
def export_mermaid(path: str | Path = "docs/graph.mmd") -> str
```

## CLI / API

- CLI (Typer, entry point `coachcrew = "coachcrew.cli:app"`): `coachcrew plan PROFILE_JSON [--chaos YAML] [--provider fake|ollama|anthropic|openai] [--json]`, `coachcrew graph` (exports Mermaid).
  Exit code 0 on success (also degraded), 1 on failed run.
- API (`api.py`, FastAPI `app`): `GET /health` -> `{"status": "ok"}`; `POST /plan` body `{"profile": ClientProfile, "chaos": ChaosConfig | null}` -> `PipelineResult` JSON; failed run -> HTTP 200 with `report.success=false` (not 500).

## Fake provider demo mode

With `LLM_PROVIDER=fake` (default) the app must work end-to-end offline: `create_llm_client` returns a
`FakeLLMClient` whose `default` produces valid JSON per agent (WP06: from simple built-in generators;
WP12 switches it to the fallback templates via `model_dump_json()`).
