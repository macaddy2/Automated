"""Runner that shells out to the `claude` CLI in headless mode.

Invokes:  claude -p <prompt> --output-format json [flags...]
and parses the JSON payload (which natively reports total_cost_usd, session_id, usage,
num_turns, subtype). This is the zero-extra-dependency backend.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from typing import Optional

from automated.runner.base import RunOptions, RunResult


class CliRunnerError(RuntimeError):
    pass


class CliRunner:
    """Headless `claude -p` runner."""

    def __init__(self, executable: str = "claude", timeout: Optional[float] = None) -> None:
        self.executable = executable
        self.timeout = timeout

    def build_argv(self, prompt: str, opts: RunOptions) -> list[str]:
        if opts.permission_mode == "bypassPermissions" or opts.dangerous_bypass:
            _guard_bypass_not_root()
            mode = "bypassPermissions"
        else:
            mode = opts.permission_mode

        argv: list[str] = [self.executable, "-p", prompt, "--output-format", "json"]
        argv += ["--permission-mode", mode]
        if opts.model:
            argv += ["--model", opts.model]
        if opts.fallback_model:
            argv += ["--fallback-model", opts.fallback_model]
        # Note: the CLI exposes no --max-turns (only the SDK does); per-tick bounds come from
        # --max-budget-usd plus the engine's max_iterations guardrail.
        if opts.max_budget_usd is not None:
            argv += ["--max-budget-usd", f"{opts.max_budget_usd:.4f}"]
        if opts.resume:
            argv += ["--resume", opts.resume]
        if opts.fork_session:
            argv += ["--fork-session"]
        for tool in opts.allowed_tools:
            argv += ["--allowedTools", tool]
        for tool in opts.disallowed_tools:
            argv += ["--disallowedTools", tool]
        if opts.bare:
            argv += ["--bare"]
        if opts.system_prompt:
            argv += ["--append-system-prompt", opts.system_prompt]
        argv += list(opts.extra_args)
        return argv

    def run(self, prompt: str, opts: RunOptions) -> RunResult:
        if shutil.which(self.executable) is None:
            raise CliRunnerError(
                f"`{self.executable}` not found on PATH. Install Claude Code or set runner.backend=mock."
            )
        argv = self.build_argv(prompt, opts)
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=self.timeout,
            cwd=opts.cwd or None,
        )
        return self._parse(proc.stdout, proc.stderr, proc.returncode)

    @staticmethod
    def _parse(stdout: str, stderr: str, returncode: int) -> RunResult:
        stdout = (stdout or "").strip()
        if not stdout:
            return RunResult(
                text=stderr.strip(),
                is_error=True,
                subtype="error_during_execution",
                raw={"returncode": returncode, "stderr": stderr},
            )
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            # stream-json or unexpected: take the last JSON line if present.
            payload = _last_json_line(stdout)
        if payload is None:
            return RunResult(
                text=stdout,
                is_error=returncode != 0,
                subtype="error_during_execution" if returncode != 0 else "success",
                raw={"returncode": returncode},
            )
        return RunResult(
            text=str(payload.get("result", payload.get("text", ""))),
            cost_usd=float(payload.get("total_cost_usd", 0.0) or 0.0),
            session_id=payload.get("session_id"),
            num_turns=int(payload.get("num_turns", 0) or 0),
            is_error=bool(payload.get("is_error", returncode != 0)),
            subtype=str(payload.get("subtype", "success")),
            usage=dict(payload.get("usage", {}) or {}),
            raw=payload,
        )


def _last_json_line(text: str) -> Optional[dict]:
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return None


def _guard_bypass_not_root() -> None:
    """bypassPermissions skips all safety checks; refuse it when running as root."""
    is_root = hasattr(os, "geteuid") and os.geteuid() == 0
    if is_root and os.environ.get("AUTOMATED_ALLOW_ROOT_BYPASS") != "1":
        raise CliRunnerError(
            "Refusing bypassPermissions while running as root. Run as a non-root user, "
            "use permission_mode=dontAsk with an allowlist, or set "
            "AUTOMATED_ALLOW_ROOT_BYPASS=1 if this is a disposable sandbox."
        )
