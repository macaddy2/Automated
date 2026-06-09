# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this is

**Automated** is an agentic loop automation framework — "build the loop, not the prompt." A
config-driven engine runs Claude (via the `claude` CLI or the Agent SDK) in durable,
guard-railed loops with mandatory self-verification and git-backed crash resume. See `README.md`
for the full story and the article it's based on.

## Commands

```bash
make test          # full suite (python -m unittest, 33 tests, fully offline — no API spend)
make lint          # light syntax check (compileall); no real linter configured yet
make dryrun        # dry-run every shipped loop (no model spend)

automated validate loops/<name>.yaml
automated dry-run  loops/<name>.yaml        # exact invocation + read-only verifier, no spend
automated run      loops/<name>.yaml
automated errand   "<goal>" --verify "<cmd>" --budget 5.00
```

Tests use stdlib `unittest` (no pytest dependency). The `automated` console script is installed
by `pip install -e .` (the SessionStart hook does this automatically on the web).

## Architecture (where things live)

- `automated/engine.py` — the **only** place the tick lifecycle lives:
  restore → (in-flight? re-drive) → pre-guardrails → run agent → self-verify → post-guardrails →
  checkpoint(+git). Touch this carefully.
- `automated/runner/` — the single `AgentRunner` protocol over `cli` / `sdk` / `mock` backends.
  **Everything else is runner-agnostic**; the `MockRunner` is what makes the whole suite offline.
- `automated/strategies/` — `continuous_work`, `interval_poller`, `orchestrator`, `pipeline`.
- `automated/verifiers/` — `shell` + `llm_judge`. **Fail-closed**: never return done=True on error.
- `automated/guardrails/` — `budget`, `iterations`, `progress` (composite), `human_gate`.
- `automated/state/` — atomic JSON checkpoint + best-effort git commits + worktrees.
- `automated/config.py` — dataclass schema; enforces the two invariants below.
- `loops/` — the four shipped example loops. `.claude/skills/` — reusable named skills loops call.

## Invariants to preserve (the framework's whole point)

1. **Every loop must define a verifier.** A loop that can't check its own work is rejected by
   `config.validate()`. Verifiers are fail-closed.
2. **Every loop must define a budget ceiling > 0.** No ceiling = billing disaster. Budget is
   tracked cumulatively in the checkpoint and honored across crashes; each tick also passes the
   *remaining* budget as the native `--max-budget-usd` cap.
3. **No-progress is composite** (git tree ∧ verifier signal ∧ agent flag). Don't simplify it to a
   single hash — that re-introduces the false-progress / false-stall bugs.
4. **Default permission mode is `dontAsk` + an allowlist.** `bypassPermissions` is opt-in and
   refused as root. Don't change the default.

## Conventions

- Keep new code runner-agnostic and covered by the `MockRunner` (no live API calls in tests).
- Add a unit test for any new guardrail/strategy/verifier; run `make test` before committing.
- The CLI exposes **no** `--max-turns` (only the SDK does) — don't emit it from `cli_runner`.
