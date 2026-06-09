"""Max-iteration guardrail.

Bounds the number of loop ticks. This is independent of the model's own --max-turns,
which bounds turns *within* a single tick. Belt and suspenders: even a loop that makes
steady tiny progress and never trips no-progress will still halt here.
"""

from __future__ import annotations

from automated.guardrails.base import GuardrailContext, GuardrailDecision


class IterationGuard:
    name = "iterations"

    def __init__(self, max_iterations: int) -> None:
        if max_iterations <= 0:
            raise ValueError("max_iterations must be > 0")
        self.max_iterations = max_iterations

    def evaluate(self, ctx: GuardrailContext) -> GuardrailDecision:
        if ctx.checkpoint.iteration >= self.max_iterations:
            return GuardrailDecision(
                stop=True,
                reason="max_iterations",
                detail=f"reached {self.max_iterations} iterations",
            )
        return GuardrailDecision.go()
