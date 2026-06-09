"""Guardrails — the mandatory stops that keep a loop from running off a cliff.

The article's three hard stops, plus a human gate:
  * budget    — cumulative USD / token ceiling (also sets the native per-run cap)
  * iterations— max ticks
  * progress  — composite no-progress detector (git tree + verifier signal + agent flag)
  * human_gate— pause for a human before a gated action (e.g. merge)
"""

from automated.guardrails.base import Guardrail, GuardrailContext, GuardrailDecision
from automated.guardrails.budget import BudgetGuard
from automated.guardrails.human_gate import HumanGate
from automated.guardrails.iterations import IterationGuard
from automated.guardrails.progress import ProgressGuard

__all__ = [
    "Guardrail",
    "GuardrailContext",
    "GuardrailDecision",
    "BudgetGuard",
    "HumanGate",
    "IterationGuard",
    "ProgressGuard",
]
