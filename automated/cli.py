"""Command-line entry point.

    automated run <loop.yaml>          run a loop to completion (or until a guardrail stops it)
    automated resume <loop.yaml>       resume a loop from its checkpoint (--approve to clear a gate)
    automated errand "<goal>" [...]    one-off: build & run an ephemeral continuous_work loop
    automated list [dir]               list available loop configs
    automated dry-run <loop.yaml>      validate + show exact invocation; run verifier read-only; NO model spend
    automated validate <loop.yaml>     schema-only validation (for CI)
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Optional

from automated import __version__
from automated.config import (
    BudgetConfig,
    ConfigError,
    GuardrailsConfig,
    LoopConfig,
    RunnerConfig,
    StrategyConfig,
    VerifierConfig,
    load_config,
)
from automated.factory import build_engine, state_paths
from automated.runner.base import RunResult
from automated.strategies.base import SIGNAL_CONTRACT, options_from_config
from automated.verifiers.base import VerifyContext


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="automated", description="Agentic loop automation framework.")
    parser.add_argument("--version", action="version", version=f"automated {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run a loop")
    p_run.add_argument("config")
    p_run.add_argument("--max-ticks", type=int, default=None)
    p_run.add_argument("--once", action="store_true", help="run a single tick then stop")

    p_resume = sub.add_parser("resume", help="resume a loop from checkpoint")
    p_resume.add_argument("config")
    p_resume.add_argument("--approve", action="store_true", help="clear a pending human gate once")
    p_resume.add_argument("--max-ticks", type=int, default=None)

    p_err = sub.add_parser("errand", help="run a one-off goal as an ephemeral loop")
    p_err.add_argument("goal")
    p_err.add_argument("--verify", default=None, help="shell command that exits 0 when done")
    p_err.add_argument("--signal", default=None, help="shell command printing a progress number")
    p_err.add_argument("--budget", type=float, default=5.0, help="USD ceiling (default 5.00)")
    p_err.add_argument("--max-iters", type=int, default=20)
    p_err.add_argument("--model", default="claude-opus-4-8")
    p_err.add_argument("--backend", default="cli", choices=["cli", "sdk", "mock"])
    p_err.add_argument("--dry-run", action="store_true")
    p_err.add_argument("--save", default=None, help="write the generated config to this path")

    p_list = sub.add_parser("list", help="list loop configs")
    p_list.add_argument("dir", nargs="?", default="loops")

    p_dry = sub.add_parser("dry-run", help="validate + show invocation; no model spend")
    p_dry.add_argument("config")

    p_val = sub.add_parser("validate", help="schema-only validation")
    p_val.add_argument("config")

    args = parser.parse_args(argv)
    try:
        return _dispatch(args)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:  # pragma: no cover
        print("\ninterrupted; checkpoint saved — resume with `automated resume`.", file=sys.stderr)
        return 130


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "validate":
        load_config(args.config)
        print(f"OK: {args.config} is valid.")
        return 0
    if args.command == "list":
        return _cmd_list(args.dir)
    if args.command == "dry-run":
        return _cmd_dry_run(load_config(args.config))
    if args.command == "run":
        cfg = load_config(args.config)
        engine = build_engine(cfg)
        result = engine.run(max_ticks=1 if args.once else args.max_ticks)
        return _report(result)
    if args.command == "resume":
        cfg = load_config(args.config)
        engine = build_engine(cfg)
        result = engine.run(max_ticks=args.max_ticks, approve=args.approve)
        return _report(result)
    if args.command == "errand":
        return _cmd_errand(args)
    return 1


def _cmd_list(directory: str) -> int:
    if not os.path.isdir(directory):
        print(f"no loop directory at {directory}", file=sys.stderr)
        return 1
    found = sorted(f for f in os.listdir(directory) if f.endswith((".yaml", ".yml")))
    if not found:
        print(f"no loop configs in {directory}")
        return 0
    print(f"loops in {directory}:")
    for name in found:
        try:
            cfg = load_config(os.path.join(directory, name))
            print(f"  {name:28} {cfg.strategy.type:16} ${cfg.guardrails.budget.usd_ceiling:>7.2f}  {cfg.description}")
        except ConfigError as exc:
            print(f"  {name:28} INVALID: {exc}")
    return 0


def _cmd_dry_run(cfg: LoopConfig) -> int:
    print(f"== dry-run: {cfg.name} ==")
    print(f"strategy : {cfg.strategy.type}")
    print(f"verifier : {cfg.verifier.type}")
    print(f"budget   : ${cfg.guardrails.budget.usd_ceiling:.2f} ceiling, "
          f"max_iterations={cfg.guardrails.max_iterations}, "
          f"no_progress after {cfg.guardrails.no_progress.ticks} ticks")
    print(f"perms    : {cfg.runner.permission_mode}  allowed_tools={cfg.runner.allowed_tools}")

    opts = options_from_config(cfg, resume_session=None)
    opts.max_budget_usd = cfg.guardrails.budget.usd_ceiling
    print("\n-- exact agent invocation (NOT executed) --")
    if cfg.runner.backend == "cli":
        from automated.runner.cli_runner import CliRunner

        argv = CliRunner().build_argv("<PROMPT>", opts)
        print(" ".join(_shquote(a) for a in argv))
    else:
        print(f"backend={cfg.runner.backend} options={opts}")
    print("\n-- system preamble (loop contract) --")
    print(SIGNAL_CONTRACT)

    print("\n-- running verifier read-only (no model spend) --")
    verifier = _safe_build_verifier(cfg)
    if verifier is None:
        print("(llm_judge verifier skipped in dry-run — it would call the model)")
    else:
        res = verifier.check(VerifyContext(workdir=cfg.workdir, last_run=RunResult()))
        print(f"verifier: done={res.done} ok={res.ok} signal={res.signal} detail={res.detail}")
        if not res.ok:
            print("WARNING: verifier could not run cleanly — fix this before a live run.")

    ck_path, repo = state_paths(cfg)
    print(f"\nstate    : checkpoint -> {ck_path}  (git={'on:'+str(repo) if repo else 'off'})")
    print("dry-run complete. No model was invoked; no money was spent.")
    return 0


def _safe_build_verifier(cfg: LoopConfig):
    if cfg.verifier.type == "llm_judge":
        return None
    from automated.factory import build_verifier

    return build_verifier(cfg)


def _cmd_errand(args: argparse.Namespace) -> int:
    verify_cmd = args.verify or "git diff --quiet && exit 1 || exit 0"  # default: done once a change lands
    cfg = LoopConfig(
        name="errand",
        description="one-off errand",
        goal=args.goal,
        strategy=StrategyConfig(type="continuous_work"),
        runner=RunnerConfig(
            backend=args.backend,
            model=args.model,
            permission_mode="dontAsk",
            allowed_tools=["Read", "Edit", "Write", "Bash"],
        ),
        verifier=VerifierConfig(type="shell", command=verify_cmd, signal_command=args.signal),
        guardrails=GuardrailsConfig(
            max_iterations=args.max_iters,
            budget=BudgetConfig(usd_ceiling=args.budget),
        ),
    )
    cfg.validate()
    if args.save:
        _save_config(cfg, args.save)
        print(f"saved errand config -> {args.save}")
    if args.dry_run:
        return _cmd_dry_run(cfg)
    print(f"errand: {args.goal}\nbudget ceiling ${args.budget:.2f}, up to {args.max_iters} ticks, verify: {verify_cmd}")
    engine = build_engine(cfg)
    return _report(engine.run())


def _save_config(cfg: LoopConfig, path: str) -> None:
    import dataclasses

    import yaml

    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(dataclasses.asdict(cfg), fh, sort_keys=False)


def _report(result) -> int:
    cp = result.checkpoint
    print(
        f"\n[{cp.status}] reason={cp.stop_reason} iterations={cp.iteration} "
        f"spent=${cp.cumulative_usd:.4f} ticks_this_run={result.ticks_run}"
    )
    return 0 if cp.status in ("done", "stopped", "awaiting_human") else 1


def _shquote(s: str) -> str:
    if s and all(c.isalnum() or c in "-_=/.:" for c in s):
        return s
    return "'" + s.replace("'", "'\\''") + "'"


if __name__ == "__main__":
    raise SystemExit(main())
