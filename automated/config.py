"""Loop configuration schema + loader.

A loop is defined declaratively in YAML. This module parses it into typed dataclasses and
enforces the framework's two non-negotiable invariants from the article:
  * every loop MUST define a verifier (a loop is only as good as its ability to check itself)
  * every loop MUST define a budget ceiling (no ceiling => infinite-loop billing disasters)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import yaml

from automated.runner.base import PERMISSION_MODES


class ConfigError(ValueError):
    """Raised when a loop config is missing or violates a framework invariant."""


@dataclass
class StrategyConfig:
    type: str = "continuous_work"  # continuous_work | interval_poller | orchestrator | pipeline
    interval: str = "10m"  # poller only; mirrors /loop default
    prompt_template: Optional[str] = None  # skill name or path to a prompt file
    stages: list[str] = field(default_factory=list)  # pipeline only
    max_workers: int = 4  # orchestrator only


@dataclass
class RunnerConfig:
    backend: str = "cli"  # cli | sdk | mock
    model: str = "claude-opus-4-8"
    fallback_model: Optional[str] = "claude-sonnet-4-6"
    effort: Optional[str] = None
    permission_mode: str = "dontAsk"
    allowed_tools: list[str] = field(default_factory=list)
    disallowed_tools: list[str] = field(default_factory=list)
    mcp_servers: list[str] = field(default_factory=list)
    bare: bool = False
    setting_sources: list[str] = field(default_factory=lambda: ["project"])
    dangerous_bypass: bool = False
    max_turns: Optional[int] = None


@dataclass
class VerifierConfig:
    type: str = "shell"  # shell | llm_judge
    command: Optional[str] = None
    success_exit_code: int = 0
    signal_command: Optional[str] = None  # emits a number => progress delta
    rubric: Optional[str] = None  # llm_judge only
    judge_model: str = "claude-haiku-4-5-20251001"
    judge_budget_usd: float = 0.10


@dataclass
class BudgetConfig:
    usd_ceiling: float = 0.0
    token_ceiling: Optional[int] = None


@dataclass
class NoProgressConfig:
    ticks: int = 4
    volatile_paths: list[str] = field(default_factory=list)


@dataclass
class HumanGateConfig:
    on: list[str] = field(default_factory=list)  # intents that pause for a human, e.g. ["merge"]


@dataclass
class GuardrailsConfig:
    max_iterations: int = 50
    budget: BudgetConfig = field(default_factory=BudgetConfig)
    no_progress: NoProgressConfig = field(default_factory=NoProgressConfig)
    human_gate: HumanGateConfig = field(default_factory=HumanGateConfig)


@dataclass
class GitConfig:
    enabled: bool = True
    branch: Optional[str] = None
    state_path: Optional[str] = None  # committed checkpoint dir, e.g. .automated/<name>


@dataclass
class StateConfig:
    git: GitConfig = field(default_factory=GitConfig)
    worktrees: bool = False
    dir: Optional[str] = None  # local (gitignored) working state dir


@dataclass
class NotifyConfig:
    on_done: Optional[str] = None
    on_budget_hit: Optional[str] = None


@dataclass
class LoopConfig:
    name: str
    goal: str
    description: str = ""
    strategy: StrategyConfig = field(default_factory=StrategyConfig)
    runner: RunnerConfig = field(default_factory=RunnerConfig)
    verifier: VerifierConfig = field(default_factory=VerifierConfig)
    guardrails: GuardrailsConfig = field(default_factory=GuardrailsConfig)
    state: StateConfig = field(default_factory=StateConfig)
    notify: NotifyConfig = field(default_factory=NotifyConfig)
    workdir: str = "."

    # ---- validation -----------------------------------------------------

    def validate(self) -> None:
        if not self.name:
            raise ConfigError("loop config requires a non-empty `name`")
        if not self.goal or not self.goal.strip():
            raise ConfigError(f"loop '{self.name}': `goal` is required")

        # Invariant 1: mandatory self-verification (fail-closed framework).
        v = self.verifier
        if v.type == "shell" and not v.command:
            raise ConfigError(
                f"loop '{self.name}': verifier.command is required for a shell verifier. "
                "Every loop must be able to check its own work."
            )
        if v.type == "llm_judge" and not v.rubric:
            raise ConfigError(
                f"loop '{self.name}': verifier.rubric is required for an llm_judge verifier."
            )
        if v.type not in ("shell", "llm_judge"):
            raise ConfigError(f"loop '{self.name}': unknown verifier.type '{v.type}'")

        # Invariant 2: mandatory budget ceiling (no runaway billing).
        if self.guardrails.budget.usd_ceiling <= 0:
            raise ConfigError(
                f"loop '{self.name}': guardrails.budget.usd_ceiling must be > 0. "
                "A loop without a dollar ceiling is a billing disaster waiting to happen."
            )
        if self.guardrails.max_iterations <= 0:
            raise ConfigError(f"loop '{self.name}': guardrails.max_iterations must be > 0")

        if self.runner.permission_mode not in PERMISSION_MODES:
            raise ConfigError(
                f"loop '{self.name}': unknown runner.permission_mode "
                f"'{self.runner.permission_mode}' (expected one of {sorted(PERMISSION_MODES)})"
            )
        if self.runner.backend not in ("cli", "sdk", "mock"):
            raise ConfigError(f"loop '{self.name}': unknown runner.backend '{self.runner.backend}'")
        if self.strategy.type not in (
            "continuous_work",
            "interval_poller",
            "orchestrator",
            "pipeline",
        ):
            raise ConfigError(f"loop '{self.name}': unknown strategy.type '{self.strategy.type}'")


# ---- loading ------------------------------------------------------------


def _build(cls, data: Optional[dict[str, Any]]):
    """Construct a dataclass from a dict, recursing into nested dataclass fields."""
    data = data or {}
    if not isinstance(data, dict):
        raise ConfigError(f"expected a mapping for {cls.__name__}, got {type(data).__name__}")
    kwargs: dict[str, Any] = {}
    import dataclasses

    type_hints = {f.name: f.type for f in dataclasses.fields(cls)}
    nested = {
        "strategy": StrategyConfig,
        "runner": RunnerConfig,
        "verifier": VerifierConfig,
        "guardrails": GuardrailsConfig,
        "budget": BudgetConfig,
        "no_progress": NoProgressConfig,
        "human_gate": HumanGateConfig,
        "state": StateConfig,
        "git": GitConfig,
        "notify": NotifyConfig,
    }
    valid = set(type_hints)
    for key, value in data.items():
        # YAML 1.1 parses bare on/off/yes/no keys as booleans; map them back to strings
        # so `human_gate: { on: [merge] }` works even unquoted.
        if isinstance(key, bool):
            key = "on" if key else "off"
        if key not in valid:
            raise ConfigError(f"{cls.__name__}: unknown field '{key}'")
        if key in nested and isinstance(value, dict):
            kwargs[key] = _build(nested[key], value)
        else:
            kwargs[key] = value
    return cls(**kwargs)


def parse_config(data: dict[str, Any]) -> LoopConfig:
    """Build and validate a LoopConfig from a plain dict."""
    cfg = _build(LoopConfig, data)
    cfg.validate()
    return cfg


def load_config(path: str) -> LoopConfig:
    """Load, parse, and validate a loop config from a YAML file."""
    with open(path, "r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: top level must be a mapping")
    return parse_config(data)
