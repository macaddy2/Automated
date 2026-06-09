"""Interval-poller strategy — cron-like, runs indefinitely (mirrors /loop).

Each tick the agent inspects the watched surface (PRs, inbox, deploys, dashboards) and acts
if there's something to do, otherwise reports idle. Unlike continuous_work, a passing verifier
means "nothing to do right now" — it does NOT stop the loop; the loop is meant to keep watching
until a guardrail (usually the budget ceiling) stops it.
"""

from __future__ import annotations

from automated.strategies.base import BaseStrategy, TickContext, parse_interval


class IntervalPollerStrategy(BaseStrategy):
    stop_on_verify = False  # idling is normal; only guardrails stop a poller

    def build_prompt(self, ctx: TickContext) -> str:
        cfg = ctx.config
        return (
            f"You are a recurring monitor named '{cfg.name}', tick #{ctx.checkpoint.iteration + 1}.\n\n"
            f"STANDING GOAL:\n{cfg.goal.strip()}\n\n"
            "Inspect the current state of everything you are responsible for. If there is "
            "actionable work, do it now and set progress_made=true. If everything is already in "
            "the desired state, do nothing and set progress_made=false with note='idle'. Never "
            "invent work just to look busy. Use `intent` to request any human-gated action."
        )

    def post_tick_delay_seconds(self, ctx: TickContext) -> float:
        return parse_interval(ctx.config.strategy.interval)
