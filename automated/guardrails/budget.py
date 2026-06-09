"""Budget guardrail — the cross-run, crash-safe dollar/token ceiling.

The native per-run cap (--max-budget-usd / max_budget_usd) protects a single process.
This guard protects the *whole loop across resumes*: it tracks cumulative spend in the
checkpoint, refuses to start a tick once the ceiling is reached, and computes the
`remaining` budget the engine passes as the next run's native cap. That combination is
what makes "simulate 3 crashes, never exceed the ceiling" hold.
"""

from __future__ import annotations

from automated.guardrails.base import GuardrailContext, GuardrailDecision

_EPSILON = 1e-6


class BudgetGuard:
    name = "budget"

    def __init__(self, usd_ceiling: float, token_ceiling: int | None = None) -> None:
        if usd_ceiling <= 0:
            raise ValueError("budget usd_ceiling must be > 0")
        self.usd_ceiling = usd_ceiling
        self.token_ceiling = token_ceiling

    def remaining_usd(self, cumulative_usd: float) -> float:
        return max(0.0, self.usd_ceiling - cumulative_usd)

    def total_tokens(self, cumulative_tokens: dict[str, int]) -> int:
        return int(cumulative_tokens.get("input_tokens", 0)) + int(
            cumulative_tokens.get("output_tokens", 0)
        )

    def evaluate(self, ctx: GuardrailContext) -> GuardrailDecision:
        cp = ctx.checkpoint
        # The native ceiling tripped inside the run itself.
        if ctx.budget_exhausted:
            return GuardrailDecision(
                stop=True,
                reason="budget_exhausted",
                detail="native per-run budget ceiling (error_max_budget_usd) reached",
            )
        if cp.cumulative_usd >= self.usd_ceiling - _EPSILON:
            return GuardrailDecision(
                stop=True,
                reason="budget_exhausted",
                detail=f"cumulative ${cp.cumulative_usd:.4f} >= ceiling ${self.usd_ceiling:.4f}",
            )
        if self.token_ceiling is not None:
            total = self.total_tokens(cp.cumulative_tokens)
            if total >= self.token_ceiling:
                return GuardrailDecision(
                    stop=True,
                    reason="token_ceiling",
                    detail=f"{total} tokens >= ceiling {self.token_ceiling}",
                )
        return GuardrailDecision.go()
