"""Composite no-progress guardrail.

A naive "did the state hash change?" detector is fragile: a loop that writes a timestamp
looks busy, and a stuck agent re-reading files looks idle. So progress this tick is a
composite OR of three independent signals:

  1. the git tree hash of tracked files changed (real edits landed), OR
  2. the verifier's numeric signal improved (e.g. failing-test count went down), OR
  3. the agent explicitly emitted progress_made=true.

We trip no-progress only when ALL three stall for `ticks` consecutive ticks. The
stale-tick counter lives in the checkpoint so it survives resumes.
"""

from __future__ import annotations

from typing import Any, Optional

from automated.guardrails.base import GuardrailContext, GuardrailDecision


class ProgressGuard:
    name = "no_progress"

    def __init__(self, ticks: int, lower_is_better: bool = True) -> None:
        self.ticks = ticks
        # Most signals (failing tests/checks) shrink toward done; flip for score-style signals.
        self.lower_is_better = lower_is_better

    def made_progress(self, ctx: GuardrailContext) -> bool:
        cp = ctx.checkpoint
        tree_changed = (
            ctx.new_tree_hash is not None
            and cp.last_tree_hash is not None
            and ctx.new_tree_hash != cp.last_tree_hash
        )
        # First observation of a tree hash counts as progress (we have no baseline yet).
        if ctx.new_tree_hash is not None and cp.last_tree_hash is None:
            tree_changed = True
        signal_improved = self._signal_improved(cp.last_signal, ctx.new_signal)
        agent_claims = bool(ctx.progress_made)
        return tree_changed or signal_improved or agent_claims

    def _signal_improved(self, old: dict[str, Any], new: dict[str, Any]) -> bool:
        old_v = _primary_number(old)
        new_v = _primary_number(new)
        if old_v is None or new_v is None:
            return False
        return new_v < old_v if self.lower_is_better else new_v > old_v

    def evaluate(self, ctx: GuardrailContext) -> GuardrailDecision:
        # Disabled when ticks <= 0 (e.g. interval pollers meant to run indefinitely).
        if self.ticks <= 0:
            return GuardrailDecision.go()
        stale = ctx.checkpoint.stale_ticks
        if stale >= self.ticks:
            return GuardrailDecision(
                stop=True,
                reason="no_progress",
                detail=f"no composite progress for {stale} consecutive ticks",
            )
        return GuardrailDecision.go()


def _primary_number(signal: dict[str, Any]) -> Optional[float]:
    """Pull the loop's scalar progress number out of a signal dict."""
    if not signal:
        return None
    for key in ("value", "failing", "failing_tests", "failing_checks", "remaining", "count"):
        if key in signal and isinstance(signal[key], (int, float)):
            return float(signal[key])
    # Fall back to the first numeric value present.
    for v in signal.values():
        if isinstance(v, (int, float)):
            return float(v)
    return None
