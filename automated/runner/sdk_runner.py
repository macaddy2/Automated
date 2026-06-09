"""Runner that uses the Python Claude Agent SDK (`claude_agent_sdk`).

Preferred when you want programmatic subagents (the coordinator/"Mayor" + worker pattern
via ClaudeAgentOptions.agents), a `can_use_tool` permission callback, or file checkpointing.
The SDK is imported lazily so the rest of the framework (and the whole test suite) works
without it installed.
"""

from __future__ import annotations

import asyncio
import os
from typing import Any, Optional

from automated.runner.base import RunOptions, RunResult


class SdkRunnerError(RuntimeError):
    pass


class SdkRunner:
    """Headless runner backed by claude_agent_sdk.query()."""

    def __init__(self) -> None:
        self._sdk: Any = None

    def _load_sdk(self) -> Any:
        if self._sdk is not None:
            return self._sdk
        try:
            import claude_agent_sdk  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on env
            raise SdkRunnerError(
                "claude_agent_sdk is not installed. `pip install claude-agent-sdk` "
                "or set runner.backend=cli."
            ) from exc
        self._sdk = claude_agent_sdk
        return self._sdk

    def _build_options(self, sdk: Any, opts: RunOptions) -> Any:
        if opts.permission_mode == "bypassPermissions" or opts.dangerous_bypass:
            _guard_bypass_not_root()
            mode = "bypassPermissions"
        else:
            mode = opts.permission_mode

        kwargs: dict[str, Any] = {
            "permission_mode": mode,
            "model": opts.model,
            "allowed_tools": list(opts.allowed_tools),
            "disallowed_tools": list(opts.disallowed_tools),
        }
        if opts.fallback_model:
            kwargs["fallback_model"] = opts.fallback_model
        if opts.max_turns is not None:
            kwargs["max_turns"] = opts.max_turns
        if opts.max_budget_usd is not None:
            kwargs["max_budget_usd"] = opts.max_budget_usd
        if opts.resume:
            kwargs["resume"] = opts.resume
            kwargs["fork_session"] = opts.fork_session
        if opts.setting_sources:
            kwargs["setting_sources"] = list(opts.setting_sources)
        if opts.effort:
            kwargs["effort"] = opts.effort
        if opts.system_prompt:
            kwargs["system_prompt"] = opts.system_prompt
        if opts.cwd:
            kwargs["cwd"] = opts.cwd
        return sdk.ClaudeAgentOptions(**kwargs)

    def run(self, prompt: str, opts: RunOptions) -> RunResult:
        sdk = self._load_sdk()
        options = self._build_options(sdk, opts)
        return asyncio.run(self._run_async(sdk, prompt, options))

    async def _run_async(self, sdk: Any, prompt: str, options: Any) -> RunResult:
        text_parts: list[str] = []
        result = RunResult()
        async for message in sdk.query(prompt=prompt, options=options):
            cls = type(message).__name__
            if cls == "AssistantMessage":
                for block in getattr(message, "content", []) or []:
                    if getattr(block, "type", None) == "text" or hasattr(block, "text"):
                        text_parts.append(getattr(block, "text", ""))
            elif cls == "ResultMessage":
                result = _result_from_message(message)
        if not result.text:
            result.text = "".join(text_parts)
        return result


def _result_from_message(message: Any) -> RunResult:
    return RunResult(
        text=str(getattr(message, "result", "") or ""),
        cost_usd=float(getattr(message, "total_cost_usd", 0.0) or 0.0),
        session_id=getattr(message, "session_id", None),
        num_turns=int(getattr(message, "num_turns", 0) or 0),
        is_error=bool(getattr(message, "is_error", False)),
        subtype=str(getattr(message, "subtype", "success")),
        usage=dict(getattr(message, "usage", {}) or {}),
        raw={"model_usage": getattr(message, "model_usage", {})},
    )


def _guard_bypass_not_root() -> None:
    is_root = hasattr(os, "geteuid") and os.geteuid() == 0
    if is_root and os.environ.get("AUTOMATED_ALLOW_ROOT_BYPASS") != "1":
        raise SdkRunnerError(
            "Refusing bypassPermissions while running as root. Use permission_mode=dontAsk "
            "with an allowlist, or set AUTOMATED_ALLOW_ROOT_BYPASS=1 in a disposable sandbox."
        )
