"""Continuous-work strategy — the autonomous build->test->fix loop and the errand runner.

Each tick the agent is handed the goal and the latest verifier feedback, and asked to make
concrete progress. The engine then re-verifies; the loop keeps going until the verifier passes
or a guardrail stops it. This is the canonical "nudge until done" pattern (/goal) made headless.
"""

from __future__ import annotations

from automated.strategies.base import BaseStrategy, TickContext, _feedback_block


class ContinuousWorkStrategy(BaseStrategy):
    stop_on_verify = True  # verifier passing == goal met == stop

    def build_prompt(self, ctx: TickContext) -> str:
        cfg = ctx.config
        return (
            f"You are running tick #{ctx.checkpoint.iteration + 1} of an autonomous loop named "
            f"'{cfg.name}'. Work toward this goal:\n\n"
            f"GOAL:\n{cfg.goal.strip()}\n\n"
            f"{_feedback_block(ctx.last_verify)}\n\n"
            "Take the single most valuable concrete action toward the goal now. Make real edits, "
            "run the relevant commands, and leave the workspace in a verifiable state. Do not "
            "claim completion — a separate verifier will check your work. If you are blocked, say "
            "so explicitly in your note and set progress_made=false."
        )
