"""Human-gate guardrail.

Some actions must never happen autonomously (merging a PR, deleting infra, sending money).
When the agent signals one of these intents, the loop stops with status `awaiting_human`
and writes a pending-approval reason; a human resumes with `automated resume --approve`.
This is the safety valve for loops that touch untrusted input (e.g. PR comments).
"""

from __future__ import annotations

from automated.guardrails.base import GuardrailContext, GuardrailDecision


class HumanGate:
    name = "human_gate"

    def __init__(self, gated_intents: list[str]) -> None:
        self.gated_intents = {i.strip().lower() for i in gated_intents if i.strip()}

    def evaluate(self, ctx: GuardrailContext) -> GuardrailDecision:
        if not self.gated_intents or not ctx.intent:
            return GuardrailDecision.go()
        if ctx.intent.strip().lower() in self.gated_intents:
            return GuardrailDecision(
                stop=True,
                reason="awaiting_human",
                detail=f"agent requested gated action '{ctx.intent}' — human approval required",
            )
        return GuardrailDecision.go()
