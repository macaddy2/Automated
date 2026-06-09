"""Guardrail protocol and shared types.

A guardrail answers one question each tick: "must we stop, regardless of whether the goal
is met?" It returns a GuardrailDecision; the engine stops on the first decision with
stop=True. Guardrails are evaluated against a GuardrailContext snapshot so they stay pure
and trivially testable against the MockRunner.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

from automated.state.checkpoint import Checkpoint


@dataclass
class GuardrailContext:
    """Everything a guardrail might need to decide, captured for one tick."""

    checkpoint: Checkpoint
    # Pre-tick phase: only checkpoint state is known.
    # Post-tick phase: the fields below are populated from the run + verifier.
    new_tree_hash: Optional[str] = None
    new_signal: dict[str, Any] = field(default_factory=dict)
    progress_made: Optional[bool] = None  # agent-claimed progress flag this tick
    intent: Optional[str] = None  # agent-requested action, e.g. "merge"
    run_cost_usd: float = 0.0
    budget_exhausted: bool = False  # native ceiling tripped this run
    phase: str = "post"  # "pre" or "post"


@dataclass
class GuardrailDecision:
    stop: bool
    reason: str = ""
    detail: str = ""

    @classmethod
    def go(cls) -> "GuardrailDecision":
        return cls(stop=False)


class Guardrail(Protocol):
    name: str

    def evaluate(self, ctx: GuardrailContext) -> GuardrailDecision:  # pragma: no cover - protocol
        ...
