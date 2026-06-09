"""Pipeline strategy — ordered stages toward a final output.

Models a linear workflow (e.g. research -> draft -> review -> publish) as a single goal with
explicit ordered acceptance criteria. The agent advances one stage per tick and reports which
stage it completed; the verifier (typically llm_judge against a rubric, plus a final artifact
check) decides when the whole pipeline is done.
"""

from __future__ import annotations

from automated.strategies.base import BaseStrategy, TickContext, _feedback_block


class PipelineStrategy(BaseStrategy):
    stop_on_verify = True

    def build_prompt(self, ctx: TickContext) -> str:
        cfg = ctx.config
        stages = cfg.strategy.stages or ["complete the goal"]
        stage_list = "\n".join(f"  {i + 1}. {s}" for i, s in enumerate(stages))
        return (
            f"You are executing the pipeline '{cfg.name}', tick #{ctx.checkpoint.iteration + 1}.\n\n"
            f"OVERALL GOAL:\n{cfg.goal.strip()}\n\n"
            f"ORDERED STAGES:\n{stage_list}\n\n"
            f"{_feedback_block(ctx.last_verify)}\n\n"
            "Determine the earliest stage that is not yet satisfied and complete exactly that "
            "stage now, persisting its output to disk. State in your note which stage you just "
            "finished. Set progress_made=true when a stage advances."
        )
