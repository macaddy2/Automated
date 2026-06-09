"""Shell verifier — done iff a command exits with the expected code.

`command` decides done/not-done by exit code. The optional `signal_command` prints a single
number (e.g. count of failing tests) used as the progress signal so the no-progress guardrail
can see "3 -> 2 -> 1" even across ticks where no files changed. Fail-closed: any exception,
missing binary, or unparseable signal yields done=False / ok=False.
"""

from __future__ import annotations

import subprocess
from typing import Optional

from automated.verifiers.base import VerifyContext, VerifyResult


class ShellVerifier:
    def __init__(
        self,
        command: str,
        success_exit_code: int = 0,
        signal_command: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> None:
        self.command = command
        self.success_exit_code = success_exit_code
        self.signal_command = signal_command
        self.timeout = timeout

    def check(self, ctx: VerifyContext) -> VerifyResult:
        try:
            proc = subprocess.run(
                self.command,
                shell=True,
                cwd=ctx.workdir,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except Exception as exc:  # noqa: BLE001 — fail-closed on ANY harness failure
            return VerifyResult(
                done=False,
                ok=False,
                detail=f"verifier command failed to run: {exc}",
            )

        done = proc.returncode == self.success_exit_code
        signal = self._read_signal(ctx)
        detail = f"exit={proc.returncode} (expected {self.success_exit_code})"
        return VerifyResult(done=done, signal=signal, ok=True, detail=detail)

    def _read_signal(self, ctx: VerifyContext) -> dict:
        if not self.signal_command:
            return {}
        try:
            proc = subprocess.run(
                self.signal_command,
                shell=True,
                cwd=ctx.workdir,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            value = float(proc.stdout.strip().split()[0])
            return {"value": value}
        except Exception:  # noqa: BLE001 — a bad signal must not crash the loop
            return {}
