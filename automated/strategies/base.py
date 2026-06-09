"""Strategy protocol, shared tick context, and the config->RunOptions mapping.

The agent learns the loop "contract" (work toward the goal; emit a signal each tick) via a
shared system preamble so every strategy speaks the same protocol to the model and the
harness can read structured progress/intent back out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Protocol

from automated.config import LoopConfig
from automated.runner.base import AgentRunner, RunOptions, RunResult
from automated.state.checkpoint import Checkpoint
from automated.verifiers.base import VerifyResult

SIGNAL_CONTRACT = (
    "When you finish this tick, emit exactly one line of the form:\n"
    "<automated-signal>{\"progress_made\": true|false, \"intent\": \"<optional action like "
    "merge/deploy/none>\", \"note\": \"<one line>\"}</automated-signal>\n"
    "Set progress_made=true only if you made real, verifiable progress toward the goal this "
    "tick. Use `intent` to request a human-gated action (e.g. \"merge\") rather than doing it."
)


@dataclass
class TickContext:
    config: LoopConfig
    runner: AgentRunner
    checkpoint: Checkpoint
    workdir: str
    last_verify: Optional[VerifyResult] = None


def options_from_config(config: LoopConfig, resume_session: Optional[str]) -> RunOptions:
    """Translate a loop's RunnerConfig into a concrete RunOptions for this tick."""
    r = config.runner
    return RunOptions(
        model=r.model,
        fallback_model=r.fallback_model,
        permission_mode=r.permission_mode,
        allowed_tools=list(r.allowed_tools),
        disallowed_tools=list(r.disallowed_tools),
        max_turns=r.max_turns,
        resume=resume_session,
        mcp_servers=list(r.mcp_servers),
        setting_sources=list(r.setting_sources),
        bare=r.bare,
        effort=r.effort,
        dangerous_bypass=r.dangerous_bypass,
        cwd=config.workdir,
        system_prompt=SIGNAL_CONTRACT,
    )


def _feedback_block(last_verify: Optional[VerifyResult]) -> str:
    if last_verify is None:
        return "This is the first tick. No verifier feedback yet."
    status = "PASSED" if last_verify.done else "NOT YET PASSED"
    lines = [f"Last self-verification: {status}. {last_verify.detail}".strip()]
    if last_verify.signal:
        lines.append(f"Verifier signal: {last_verify.signal}")
    if not last_verify.ok:
        lines.append("NOTE: the verifier could not run cleanly — treat the goal as unmet.")
    return "\n".join(lines)


class Strategy(Protocol):
    stop_on_verify: bool

    def build_prompt(self, ctx: TickContext) -> str: ...

    def tick(self, ctx: TickContext) -> RunResult: ...

    def post_tick_delay_seconds(self, ctx: TickContext) -> float: ...


class BaseStrategy:
    """Shared tick mechanics; subclasses supply build_prompt and stop_on_verify."""

    stop_on_verify: bool = True

    def build_prompt(self, ctx: TickContext) -> str:  # pragma: no cover - abstract
        raise NotImplementedError

    def tick(self, ctx: TickContext) -> RunResult:
        prompt = self.build_prompt(ctx)
        opts = options_from_config(ctx.config, ctx.checkpoint.claude_session_id)
        return ctx.runner.run(prompt, opts)

    def post_tick_delay_seconds(self, ctx: TickContext) -> float:
        return 0.0


def parse_interval(interval: str) -> float:
    """Parse '5m' / '30s' / '2h' / '90' into seconds."""
    interval = str(interval).strip().lower()
    match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([smhd]?)", interval)
    if not match:
        raise ValueError(f"invalid interval '{interval}' (use forms like 30s, 5m, 2h, 1d)")
    value = float(match.group(1))
    unit = match.group(2) or "s"
    return value * {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]
