"""Assemble a ready-to-run Engine from a LoopConfig.

Centralizes the wiring of runner backend, strategy, verifier, budget guard, checkpoint store,
git repo detection, and telemetry, so both the CLI and tests build engines the same way.
Tests pass `runner_override=MockRunner(...)` to keep everything deterministic and offline.
"""

from __future__ import annotations

import os
from typing import Optional

from automated.config import LoopConfig
from automated.engine import Engine
from automated.guardrails.budget import BudgetGuard
from automated.runner.base import AgentRunner
from automated.state import git_state
from automated.state.checkpoint import CheckpointStore
from automated.strategies.continuous_work import ContinuousWorkStrategy
from automated.strategies.interval_poller import IntervalPollerStrategy
from automated.strategies.orchestrator import OrchestratorStrategy
from automated.strategies.pipeline import PipelineStrategy
from automated.telemetry import Telemetry
from automated.verifiers.llm_judge import LlmJudgeVerifier
from automated.verifiers.shell import ShellVerifier

_STRATEGIES = {
    "continuous_work": ContinuousWorkStrategy,
    "interval_poller": IntervalPollerStrategy,
    "orchestrator": OrchestratorStrategy,
    "pipeline": PipelineStrategy,
}


def build_runner(config: LoopConfig) -> AgentRunner:
    backend = config.runner.backend
    if backend == "cli":
        from automated.runner.cli_runner import CliRunner

        return CliRunner()
    if backend == "sdk":
        from automated.runner.sdk_runner import SdkRunner

        return SdkRunner()
    if backend == "mock":
        from automated.runner.mock_runner import MockRunner

        return MockRunner()
    raise ValueError(f"unknown runner backend '{backend}'")


def build_strategy(config: LoopConfig):
    return _STRATEGIES[config.strategy.type]()


def build_verifier(config: LoopConfig):
    v = config.verifier
    if v.type == "shell":
        return ShellVerifier(
            command=v.command or "true",
            success_exit_code=v.success_exit_code,
            signal_command=v.signal_command,
        )
    if v.type == "llm_judge":
        return LlmJudgeVerifier(
            rubric=v.rubric or "",
            judge_model=v.judge_model,
            judge_budget_usd=v.judge_budget_usd,
        )
    raise ValueError(f"unknown verifier type '{v.type}'")


def state_paths(config: LoopConfig) -> tuple[str, Optional[str]]:
    """Return (checkpoint_path, git_repo_or_None)."""
    git_cfg = config.state.git
    repo = None
    if git_cfg.enabled and git_state.is_git_repo(config.workdir):
        repo = config.workdir
    if repo:
        base = git_cfg.state_path or f".automated/{config.name}"
        base = os.path.join(config.workdir, base)
    else:
        base = config.state.dir or os.path.join("state", config.name)
    return os.path.join(base, "checkpoint.json"), repo


def build_engine(
    config: LoopConfig,
    runner_override: Optional[AgentRunner] = None,
    echo: bool = True,
) -> Engine:
    config.validate()
    runner = runner_override or build_runner(config)
    strategy = build_strategy(config)
    verifier = build_verifier(config)
    budget = BudgetGuard(
        usd_ceiling=config.guardrails.budget.usd_ceiling,
        token_ceiling=config.guardrails.budget.token_ceiling,
    )
    checkpoint_path, repo = state_paths(config)
    store = CheckpointStore(checkpoint_path)
    telemetry_path = os.path.join(os.path.dirname(checkpoint_path), "telemetry.jsonl")
    telemetry = Telemetry(telemetry_path, echo=echo)
    return Engine(
        config=config,
        runner=runner,
        strategy=strategy,
        verifier=verifier,
        budget=budget,
        store=store,
        telemetry=telemetry,
        repo=repo,
    )
