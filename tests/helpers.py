"""Shared test helpers: config builders and scripted test doubles."""

from __future__ import annotations

from typing import Optional

from automated.config import (
    BudgetConfig,
    GuardrailsConfig,
    LoopConfig,
    NoProgressConfig,
    RunnerConfig,
    StrategyConfig,
    VerifierConfig,
)
from automated.runner.base import RunOptions, RunResult
from automated.verifiers.base import VerifyContext, VerifyResult


def make_config(
    tmpdir: str,
    name: str = "t",
    usd_ceiling: float = 1.0,
    max_iterations: int = 10,
    no_progress_ticks: int = 0,
    strategy: str = "continuous_work",
    human_gate: Optional[list[str]] = None,
) -> LoopConfig:
    cfg = LoopConfig(
        name=name,
        goal="reach the goal",
        strategy=StrategyConfig(type=strategy),
        runner=RunnerConfig(backend="mock", allowed_tools=["Read"]),
        verifier=VerifierConfig(type="shell", command="true"),
        guardrails=GuardrailsConfig(
            max_iterations=max_iterations,
            budget=BudgetConfig(usd_ceiling=usd_ceiling),
            no_progress=NoProgressConfig(ticks=no_progress_ticks),
        ),
        workdir=tmpdir,
    )
    cfg.state.git.enabled = False
    cfg.state.dir = tmpdir
    if human_gate:
        cfg.guardrails.human_gate.on = human_gate
    cfg.validate()
    return cfg


class FakeVerifier:
    """Returns scripted VerifyResults in order; repeats the last one when exhausted."""

    def __init__(self, results: list[VerifyResult]) -> None:
        self.results = list(results)
        self._last = results[-1] if results else VerifyResult(done=False)

    def check(self, ctx: VerifyContext) -> VerifyResult:
        if self.results:
            self._last = self.results.pop(0)
        return self._last


class CapRespectingRunner:
    """Mock runner that honors opts.max_budget_usd, emulating the native ceiling.

    Returns `per_tick` cost, clamped to the remaining budget the engine passes in, and reports
    subtype=error_max_budget_usd when it had to clamp — exactly how the real CLI/SDK behave.
    """

    def __init__(self, per_tick: float, text: str = "", session: str = "s") -> None:
        self.per_tick = per_tick
        self.text = text
        self.session = session
        self.calls: list[RunOptions] = []

    def run(self, prompt: str, opts: RunOptions) -> RunResult:
        self.calls.append(opts)
        cap = opts.max_budget_usd if opts.max_budget_usd is not None else self.per_tick
        cost = min(self.per_tick, cap)
        capped = cost < self.per_tick
        return RunResult(
            text=self.text,
            cost_usd=cost,
            session_id=self.session,
            subtype="error_max_budget_usd" if capped else "success",
            usage={"input_tokens": 100, "output_tokens": 50},
        )
