"""Strategies decide *what* to run each tick and how to read the result.

  * continuous_work — work a goal until the verifier passes (build->test->fix, errands)
  * interval_poller — cron-like; check & act on a schedule, runs indefinitely (mirrors /loop)
  * orchestrator    — a coordinator dispatching worktree sub-agents (PR babysitter)
  * pipeline        — ordered stages toward an output (research -> draft -> review)
"""

from automated.strategies.base import Strategy, TickContext, options_from_config
from automated.strategies.continuous_work import ContinuousWorkStrategy
from automated.strategies.interval_poller import IntervalPollerStrategy

__all__ = [
    "Strategy",
    "TickContext",
    "options_from_config",
    "ContinuousWorkStrategy",
    "IntervalPollerStrategy",
]
