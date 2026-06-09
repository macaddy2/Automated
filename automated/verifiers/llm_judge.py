"""LLM-judge verifier — mirrors the /goal pattern.

For goals that have no shell oracle (a draft "reads well", an answer "is complete"), a cheap
model judges the latest output against a rubric and returns a strict JSON verdict. Runs on a
small model (Haiku) under its own tiny budget so the judge never becomes a cost sink. Still
fail-closed: an unparseable verdict is treated as not-done.
"""

from __future__ import annotations

import json
import re

from automated.runner.base import RunOptions
from automated.verifiers.base import VerifyContext, VerifyResult

_VERDICT_RE = re.compile(r"\{.*\}", re.DOTALL)

_JUDGE_TEMPLATE = """You are a strict verification judge. Decide whether the work below \
satisfies the rubric. Respond with ONLY a JSON object: {{"done": true|false, "score": 0-100, \
"reason": "..."}}.

RUBRIC:
{rubric}

WORK TO JUDGE:
{work}
"""


class LlmJudgeVerifier:
    def __init__(
        self,
        rubric: str,
        judge_model: str = "claude-haiku-4-5-20251001",
        judge_budget_usd: float = 0.10,
    ) -> None:
        self.rubric = rubric
        self.judge_model = judge_model
        self.judge_budget_usd = judge_budget_usd

    def check(self, ctx: VerifyContext) -> VerifyResult:
        if ctx.runner is None:
            return VerifyResult(done=False, ok=False, detail="llm_judge requires a runner")
        work = ctx.last_run.text if ctx.last_run else ""
        prompt = _JUDGE_TEMPLATE.format(rubric=self.rubric, work=work or "(no output)")
        opts = RunOptions(
            model=self.judge_model,
            permission_mode="plan",  # judge reasons only; no tools needed
            max_budget_usd=self.judge_budget_usd,
            allowed_tools=[],
        )
        try:
            result = ctx.runner.run(prompt, opts)
        except Exception as exc:  # noqa: BLE001 — fail-closed
            return VerifyResult(done=False, ok=False, detail=f"judge failed: {exc}")

        verdict = _parse_verdict(result.text)
        if verdict is None:
            return VerifyResult(
                done=False,
                ok=False,
                detail="judge returned no parseable verdict",
                cost_usd=result.cost_usd,
            )
        score = verdict.get("score")
        signal = {"value": float(100 - score)} if isinstance(score, (int, float)) else {}
        return VerifyResult(
            done=bool(verdict.get("done", False)),
            signal=signal,
            ok=True,
            detail=str(verdict.get("reason", "")),
            cost_usd=result.cost_usd,
        )


def _parse_verdict(text: str):
    if not text:
        return None
    match = _VERDICT_RE.search(text)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, ValueError):
        return None
