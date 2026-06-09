"""Core runner protocol and data types.

A *runner* takes a prompt + options and returns a normalized RunResult, regardless
of whether the underlying invocation is the `claude` CLI, the Python Agent SDK, or a
deterministic test double. The engine, strategies, verifiers, and guardrails only ever
see this protocol — never a concrete runner — so the same tests prove every backend.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol, runtime_checkable

# Permission modes understood by the platform (June 2026).
#   dontAsk          — non-interactive; auto-denies anything not in the allowlist (default for loops)
#   acceptEdits      — auto-accept file edits, still gate other tools
#   auto             — run with a background safety classifier; "keep going" without asking
#   plan             — planning only, no mutations
#   default          — interactive prompting (not usable headless)
#   bypassPermissions— skip ALL checks; refuses to run as root; isolated sandboxes only
PERMISSION_MODES = {
    "dontAsk",
    "acceptEdits",
    "auto",
    "plan",
    "default",
    "bypassPermissions",
}

# The agent communicates structured loop signals back to the harness by emitting a
# single tagged JSON block anywhere in its final message, e.g.:
#   <automated-signal>{"progress_made": true, "intent": "merge", "note": "fixed 2 of 3"}</automated-signal>
# This is how a loop reads "did real work happen this tick" and "does the agent want a
# human-gated action" without parsing free text.
_SIGNAL_RE = re.compile(
    r"<automated-signal>\s*(\{.*?\})\s*</automated-signal>",
    re.DOTALL,
)


def parse_agent_signal(text: str) -> dict[str, Any]:
    """Extract the last <automated-signal>{...}</automated-signal> JSON block from text.

    Returns {} when absent or unparseable — a missing/garbled signal must never be read
    as "progress was made" (that would defeat the no-progress guardrail).
    """
    if not text:
        return {}
    matches = _SIGNAL_RE.findall(text)
    if not matches:
        return {}
    try:
        data = json.loads(matches[-1])
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, ValueError):
        return {}


@dataclass
class RunOptions:
    """Everything a runner needs for one invocation of the agent."""

    model: str = "claude-opus-4-8"
    fallback_model: Optional[str] = None
    permission_mode: str = "dontAsk"
    allowed_tools: list[str] = field(default_factory=list)
    disallowed_tools: list[str] = field(default_factory=list)
    max_turns: Optional[int] = None
    # Native per-run hard dollar ceiling (CLI --max-budget-usd / SDK max_budget_usd).
    # The engine sets this to the *remaining* budget each tick so a single run is
    # fail-safe even if loop-level accounting has a bug.
    max_budget_usd: Optional[float] = None
    resume: Optional[str] = None  # claude session id to resume the model's own context
    fork_session: bool = False
    mcp_servers: list[str] = field(default_factory=list)
    setting_sources: list[str] = field(default_factory=list)  # SDK: load .claude/ skills
    bare: bool = False  # hermetic run (skip auto-discovery of skills/hooks/MCP/CLAUDE.md)
    effort: Optional[str] = None
    dangerous_bypass: bool = False  # opt-in to bypassPermissions; refused as root
    cwd: Optional[str] = None
    system_prompt: Optional[str] = None
    extra_args: list[str] = field(default_factory=list)


@dataclass
class RunResult:
    """Normalized result of one agent invocation."""

    text: str = ""
    cost_usd: float = 0.0
    session_id: Optional[str] = None
    num_turns: int = 0
    is_error: bool = False
    # success | error_max_turns | error_max_budget_usd | error_during_execution | ...
    subtype: str = "success"
    usage: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def signal(self) -> dict[str, Any]:
        """The structured loop signal the agent emitted this tick (or {})."""
        return parse_agent_signal(self.text)

    @property
    def progress_made(self) -> bool:
        return bool(self.signal.get("progress_made", False))

    @property
    def intent(self) -> Optional[str]:
        val = self.signal.get("intent")
        return str(val) if val else None

    @property
    def budget_exhausted(self) -> bool:
        return self.subtype == "error_max_budget_usd"


@runtime_checkable
class AgentRunner(Protocol):
    """A thing that can run the agent once and return a normalized RunResult."""

    def run(self, prompt: str, opts: RunOptions) -> RunResult:  # pragma: no cover - protocol
        ...
