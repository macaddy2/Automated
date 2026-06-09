"""Verifier protocol and shared types.

A verifier answers "is the goal met?" and emits a numeric `signal` used for progress
deltas. The cardinal rule is FAIL-CLOSED: if the verifier cannot determine success — the
test harness crashed, the command is missing, the judge errored — it must return done=False,
never done=True. An open loop that assumes success is "a machine for generating confident
mistakes."
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

from automated.runner.base import AgentRunner, RunResult


@dataclass
class VerifyContext:
    workdir: str
    last_run: Optional[RunResult] = None
    runner: Optional[AgentRunner] = None  # for llm_judge


@dataclass
class VerifyResult:
    done: bool
    signal: dict[str, Any] = field(default_factory=dict)
    ok: bool = True  # False => the verifier itself failed to run (still treated as not done)
    detail: str = ""
    cost_usd: float = 0.0  # llm_judge spend, folded into the budget


class Verifier(Protocol):
    def check(self, ctx: VerifyContext) -> VerifyResult:  # pragma: no cover - protocol
        ...
