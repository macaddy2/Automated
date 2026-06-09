"""The loop engine — the single place the tick lifecycle lives.

Per tick:
    restore -> (in-flight? re-drive) -> pre-guardrails -> mark in-flight (+commit)
    -> build prompt -> run agent (native budget cap = remaining) -> self-verify (fail-closed)
    -> update cost/tokens/session -> compute progress -> post-guardrails
    -> checkpoint (+commit) -> stop or continue (optionally sleep for pollers)

The engine never imports a concrete runner — only the AgentRunner protocol — so the same
code path is exercised by the CLI, the SDK, and the deterministic MockRunner in tests.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Callable, Optional

from automated.config import LoopConfig
from automated.guardrails.base import GuardrailContext, GuardrailDecision
from automated.guardrails.budget import BudgetGuard
from automated.guardrails.human_gate import HumanGate
from automated.guardrails.iterations import IterationGuard
from automated.guardrails.progress import ProgressGuard
from automated.runner.base import AgentRunner
from automated.state import git_state
from automated.state.checkpoint import Checkpoint, CheckpointStore
from automated.strategies.base import Strategy, TickContext, options_from_config
from automated.telemetry import Telemetry
from automated.verifiers.base import VerifyContext, VerifyResult, Verifier


@dataclass
class EngineResult:
    checkpoint: Checkpoint
    ticks_run: int


class Engine:
    def __init__(
        self,
        config: LoopConfig,
        runner: AgentRunner,
        strategy: Strategy,
        verifier: Verifier,
        budget: BudgetGuard,
        store: CheckpointStore,
        telemetry: Telemetry,
        repo: Optional[str] = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self.runner = runner
        self.strategy = strategy
        self.verifier = verifier
        self.budget = budget
        self.store = store
        self.telemetry = telemetry
        self.repo = repo  # git repo path, or None when git persistence is disabled
        self.sleeper = sleeper
        self._git_warned = False

        g = config.guardrails
        self.iteration_guard = IterationGuard(g.max_iterations)
        self.progress_guard = ProgressGuard(g.no_progress.ticks)
        self.human_gate = HumanGate(g.human_gate.on)
        # The loop's OWN state (checkpoint + transcripts under .automated/) changes every tick;
        # it must never be counted as work progress, or no-progress detection is defeated.
        self._volatile = list(g.no_progress.volatile_paths) + [".automated", ".automated/*"]

    # ---- public API -----------------------------------------------------

    def run(
        self,
        max_ticks: Optional[int] = None,
        approve: bool = False,
        sleep_between: bool = True,
    ) -> EngineResult:
        cp = self.store.load() or Checkpoint(loop=self.config.name)
        if self.repo and self.config.state.git.branch:
            git_state.ensure_branch(self.repo, self.config.state.git.branch)

        if cp.in_flight_tick is not None:
            self.telemetry.event(
                "resume", loop=cp.loop, iteration=cp.iteration, note="re-driving in-flight tick"
            )
        approve_once = approve and cp.status == "awaiting_human"
        cp.status = "running"
        cp.stop_reason = None
        self.telemetry.event("start", loop=cp.loop, strategy=type(self.strategy).__name__)

        ticks_run = 0
        while True:
            if max_ticks is not None and ticks_run >= max_ticks:
                break

            pre_stop = self._pre_guardrails(cp)
            if pre_stop.stop:
                self._finish(cp, pre_stop)
                break

            try:
                stop = self._tick(cp, approve_once)
            except Exception as exc:  # noqa: BLE001 — keep in-flight marker for resume
                cp.status = "failed"
                cp.stop_reason = f"runner_error: {exc}"
                self._persist(cp, commit_msg=f"{cp.loop}: tick failed @ {cp.iteration}")
                self.telemetry.event("stop", reason="runner_error", detail=str(exc))
                raise
            approve_once = False
            ticks_run += 1

            if stop is not None:
                self._finish(cp, stop)
                break
            if self.strategy.stop_on_verify is False and sleep_between:
                delay = self.strategy.post_tick_delay_seconds(self._tick_ctx(cp, None))
                if delay > 0:
                    self.sleeper(delay)

        return EngineResult(checkpoint=cp, ticks_run=ticks_run)

    # ---- internals ------------------------------------------------------

    def _pre_guardrails(self, cp: Checkpoint) -> GuardrailDecision:
        ctx = GuardrailContext(checkpoint=cp, phase="pre")
        for guard in (self.budget, self.iteration_guard):
            decision = guard.evaluate(ctx)
            if decision.stop:
                return decision
        return GuardrailDecision.go()

    def _tick(self, cp: Checkpoint, approve_once: bool) -> Optional[GuardrailDecision]:
        # Mark in-flight and persist BEFORE running, so a crash mid-run is detectable.
        cp.in_flight_tick = {"iteration": cp.iteration, "started_at": time.time()}
        self._persist(cp, commit_msg=f"{cp.loop}: begin tick {cp.iteration}")

        last_verify = self._last_verify_from(cp)
        tick_ctx = self._tick_ctx(cp, last_verify)
        prompt = self.strategy.build_prompt(tick_ctx)

        opts = options_from_config(self.config, cp.claude_session_id)
        opts.max_budget_usd = round(self.budget.remaining_usd(cp.cumulative_usd), 4)
        result = self.runner.run(prompt, opts)

        # Account for spend + session continuity immediately.
        cp.cumulative_usd += result.cost_usd
        cp.add_tokens(result.usage)
        if result.session_id:
            cp.claude_session_id = result.session_id

        # Mandatory self-verification (fail-closed).
        verify = self.verifier.check(
            VerifyContext(workdir=self.config.workdir, last_run=result, runner=self.runner)
        )
        cp.cumulative_usd += verify.cost_usd  # judge spend counts against the budget

        # Compute progress using the OLD baselines still in the checkpoint.
        new_tree = git_state.tree_hash(self.repo, self._volatile) if self.repo else None
        post_ctx = GuardrailContext(
            checkpoint=cp,
            new_tree_hash=new_tree,
            new_signal=verify.signal,
            progress_made=result.progress_made,
            intent=result.intent,
            run_cost_usd=result.cost_usd,
            budget_exhausted=result.budget_exhausted,
            phase="post",
        )
        made = self.progress_guard.made_progress(post_ctx)
        cp.stale_ticks = 0 if made else cp.stale_ticks + 1

        # Now advance baselines + counters and clear in-flight.
        if new_tree is not None:
            cp.last_tree_hash = new_tree
        if verify.signal:
            cp.last_signal = verify.signal
        cp.iteration += 1
        cp.in_flight_tick = None
        self._record_transcript(cp, result.text)

        self.telemetry.event(
            "tick",
            iteration=cp.iteration,
            run_cost_usd=result.cost_usd,
            cumulative_usd=round(cp.cumulative_usd, 4),
            verified_done=verify.done,
            verifier_ok=verify.ok,
            progress_made=made,
            intent=result.intent,
            subtype=result.subtype,
        )

        stop = self._post_guardrails(post_ctx, approve_once)
        self._persist(cp, commit_msg=f"{cp.loop}: tick {cp.iteration} (${cp.cumulative_usd:.4f})")

        if stop is not None:
            return stop
        if verify.done and self.strategy.stop_on_verify:
            return GuardrailDecision(stop=True, reason="goal_met", detail=verify.detail)
        return None

    def _post_guardrails(
        self, ctx: GuardrailContext, approve_once: bool
    ) -> Optional[GuardrailDecision]:
        for guard in (self.budget, self.progress_guard):
            decision = guard.evaluate(ctx)
            if decision.stop:
                return decision
        gate = self.human_gate.evaluate(ctx)
        if gate.stop and not approve_once:
            return gate
        return None

    def _finish(self, cp: Checkpoint, decision: GuardrailDecision) -> None:
        cp.stop_reason = decision.reason
        if decision.reason == "goal_met":
            cp.status = "done"
        elif decision.reason == "awaiting_human":
            cp.status = "awaiting_human"
        else:
            cp.status = "stopped"
        self._persist(cp, commit_msg=f"{cp.loop}: stop [{decision.reason}]")
        self.telemetry.event("stop", reason=decision.reason, detail=decision.detail)

    # ---- helpers --------------------------------------------------------

    def _tick_ctx(self, cp: Checkpoint, last_verify: Optional[VerifyResult]) -> TickContext:
        return TickContext(
            config=self.config,
            runner=self.runner,
            checkpoint=cp,
            workdir=self.config.workdir,
            last_verify=last_verify,
        )

    def _last_verify_from(self, cp: Checkpoint) -> Optional[VerifyResult]:
        if not cp.last_signal and cp.iteration == 0:
            return None
        # Reconstruct a lightweight feedback view from the checkpoint for the next prompt.
        return VerifyResult(done=False, signal=dict(cp.last_signal), ok=True, detail="(prior tick)")

    def _persist(self, cp: Checkpoint, commit_msg: str) -> None:
        # The atomic local checkpoint is the primary durability guarantee.
        self.store.save(cp)
        # The git commit is a best-effort bonus (cross-container crash survival). If it fails
        # — e.g. commit signing is unavailable — warn once and keep going; never crash the loop.
        if self.repo and self.config.state.git.enabled:
            state_path = self.config.state.git.state_path or f".automated/{cp.loop}"
            try:
                git_state.commit_all(self.repo, commit_msg, paths=[state_path])
            except git_state.GitError as exc:
                if not self._git_warned:
                    self.telemetry.event("git_warn", detail=str(exc).splitlines()[0])
                    self._git_warned = True

    def _record_transcript(self, cp: Checkpoint, text: str) -> None:
        if not text:
            return
        base = os.path.dirname(os.path.abspath(self.store.path))
        ticks_dir = os.path.join(base, "ticks")
        os.makedirs(ticks_dir, exist_ok=True)
        rel = os.path.join("ticks", f"{cp.iteration:04d}.txt")
        with open(os.path.join(base, rel), "w", encoding="utf-8") as fh:
            fh.write(text)
        if rel not in cp.transcript_pointers:
            cp.transcript_pointers.append(rel)
