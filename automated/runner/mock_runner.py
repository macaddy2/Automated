"""Deterministic test-double runner — the keystone of the test suite.

Scripted RunResults (or callables) let every engine/guardrail/strategy/config test run
fully deterministically with zero API calls. This is also what `--dry-run` could swap in
to exercise control flow without spending a cent.
"""

from __future__ import annotations

from typing import Callable, Optional, Union

from automated.runner.base import RunOptions, RunResult

ScriptItem = Union[RunResult, Callable[[str, RunOptions], RunResult]]


class MockRunner:
    """A runner that returns pre-scripted results.

    Args:
        script: a list of RunResults or callables(prompt, opts) -> RunResult, consumed
            in order. When exhausted, `default` is returned for every subsequent call.
        default: result returned once the script is exhausted.
    """

    def __init__(
        self,
        script: Optional[list[ScriptItem]] = None,
        default: Optional[RunResult] = None,
    ) -> None:
        self.script: list[ScriptItem] = list(script or [])
        self.default = default or RunResult(text="(mock) no-op", cost_usd=0.0)
        self.calls: list[tuple[str, RunOptions]] = []

    def run(self, prompt: str, opts: RunOptions) -> RunResult:
        self.calls.append((prompt, opts))
        if self.script:
            item = self.script.pop(0)
            result = item(prompt, opts) if callable(item) else item
        else:
            result = self.default
        if result.session_id is None:
            result.session_id = "mock-session"
        return result

    @property
    def call_count(self) -> int:
        return len(self.calls)
