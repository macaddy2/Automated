"""Orchestrator strategy — a coordinator ("Mayor") dispatching isolated sub-tasks.

Gas Town style: a coordinator looks at the watched surface, breaks work into independent
sub-tasks, and runs each in its own git worktree so concurrent writers never collide. With the
SDK backend the coordinator can spawn real programmatic subagents (ClaudeAgentOptions.agents);
with the CLI backend it drives worktrees itself via the tools in its allowlist. State lives in
git, so a crashed coordinator resumes by re-reading the worktrees and open work.
"""

from __future__ import annotations

from automated.strategies.base import BaseStrategy, TickContext, _feedback_block, parse_interval


class OrchestratorStrategy(BaseStrategy):
    stop_on_verify = False  # coordinators run until a guardrail or human gate stops them

    def build_prompt(self, ctx: TickContext) -> str:
        cfg = ctx.config
        worktree_note = (
            "For each independent sub-task, create an isolated git worktree "
            "(`git worktree add ../wt-<task> -b automated/<task>`), do the work there, verify it, "
            "then integrate. Never let two sub-tasks edit the same working tree."
            if cfg.state.worktrees
            else "Handle sub-tasks sequentially in the current working tree."
        )
        return (
            f"You are the coordinator of loop '{cfg.name}', tick #{ctx.checkpoint.iteration + 1}.\n\n"
            f"MISSION:\n{cfg.goal.strip()}\n\n"
            f"{_feedback_block(ctx.last_verify)}\n\n"
            "Survey the current state, identify the highest-value independent sub-tasks "
            f"(up to {cfg.strategy.max_workers}), and dispatch them. {worktree_note}\n"
            "Keep destructive/irreversible actions out of scope: request them via `intent` "
            "instead of performing them. Set progress_made=true only if real work landed."
        )

    def post_tick_delay_seconds(self, ctx: TickContext) -> float:
        # Orchestrators that watch a surface poll on the configured interval.
        try:
            return parse_interval(ctx.config.strategy.interval)
        except ValueError:
            return 0.0
