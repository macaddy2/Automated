import os
import tempfile
import unittest

from automated.engine import Engine
from automated.factory import build_strategy
from automated.guardrails.budget import BudgetGuard
from automated.runner.base import RunResult
from automated.runner.mock_runner import MockRunner
from automated.state.checkpoint import Checkpoint, CheckpointStore
from automated.telemetry import Telemetry
from automated.verifiers.base import VerifyResult
from tests.helpers import CapRespectingRunner, FakeVerifier, make_config


def build_engine(cfg, runner, verifier, sleeper=lambda s: None):
    return Engine(
        config=cfg,
        runner=runner,
        strategy=build_strategy(cfg),
        verifier=verifier,
        budget=BudgetGuard(
            cfg.guardrails.budget.usd_ceiling, cfg.guardrails.budget.token_ceiling
        ),
        store=CheckpointStore(os.path.join(cfg.state.dir, "checkpoint.json")),
        telemetry=Telemetry(None, echo=False),
        repo=None,
        sleeper=sleeper,
    )


class TestEngineHappyPath(unittest.TestCase):
    def test_runs_until_verifier_passes(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d, max_iterations=10)
            runner = MockRunner(default=RunResult(text="ok", cost_usd=0.01))
            verifier = FakeVerifier(
                [VerifyResult(done=False), VerifyResult(done=True, detail="green")]
            )
            result = build_engine(cfg, runner, verifier).run()
            self.assertEqual(result.checkpoint.status, "done")
            self.assertEqual(result.checkpoint.stop_reason, "goal_met")
            self.assertEqual(result.checkpoint.iteration, 2)


class TestEngineBudget(unittest.TestCase):
    def test_never_exceeds_ceiling_in_one_run(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d, usd_ceiling=1.0, max_iterations=100)
            runner = CapRespectingRunner(per_tick=0.4)
            verifier = FakeVerifier([VerifyResult(done=False)])
            result = build_engine(cfg, runner, verifier).run()
            self.assertLessEqual(result.checkpoint.cumulative_usd, 1.0 + 1e-9)
            self.assertEqual(result.checkpoint.stop_reason, "budget_exhausted")

    def test_never_exceeds_ceiling_across_crashes(self):
        # Simulate the container dying after every single tick: a fresh Engine each time,
        # reloading the persisted checkpoint. Cumulative spend must still honor the ceiling.
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d, usd_ceiling=1.0, max_iterations=100)
            verifier_results = [VerifyResult(done=False)]
            for _ in range(20):
                runner = CapRespectingRunner(per_tick=0.4)
                engine = build_engine(cfg, runner, FakeVerifier(list(verifier_results)))
                engine.run(max_ticks=1)
            store = CheckpointStore(os.path.join(cfg.state.dir, "checkpoint.json"))
            cp = store.load()
            self.assertLessEqual(cp.cumulative_usd, 1.0 + 1e-9)

    def test_passes_remaining_budget_as_native_cap(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d, usd_ceiling=1.0, max_iterations=2)
            runner = CapRespectingRunner(per_tick=0.3)
            build_engine(cfg, runner, FakeVerifier([VerifyResult(done=False)])).run(max_ticks=2)
            # first tick cap == full ceiling; second tick cap == ceiling - first cost
            self.assertAlmostEqual(runner.calls[0].max_budget_usd, 1.0, places=4)
            self.assertAlmostEqual(runner.calls[1].max_budget_usd, 0.7, places=4)


class TestEngineNoProgress(unittest.TestCase):
    def test_stops_when_no_progress(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d, no_progress_ticks=2, max_iterations=50, usd_ceiling=100)
            runner = MockRunner(default=RunResult(text="no signal", cost_usd=0.0))
            verifier = FakeVerifier([VerifyResult(done=False)])
            result = build_engine(cfg, runner, verifier).run()
            self.assertEqual(result.checkpoint.stop_reason, "no_progress")
            self.assertEqual(result.checkpoint.iteration, 2)


class TestEngineHumanGate(unittest.TestCase):
    def test_gate_then_approve(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d, human_gate=["merge"], usd_ceiling=100, max_iterations=50)
            text = '<automated-signal>{"progress_made": true, "intent": "merge"}</automated-signal>'
            verifier = FakeVerifier([VerifyResult(done=False)])
            r1 = build_engine(cfg, MockRunner(default=RunResult(text=text, cost_usd=0.0)), verifier).run(
                max_ticks=5
            )
            self.assertEqual(r1.checkpoint.status, "awaiting_human")
            self.assertEqual(r1.checkpoint.stop_reason, "awaiting_human")

            # Approve once: the gated tick should proceed rather than immediately re-stop.
            verifier2 = FakeVerifier([VerifyResult(done=False)])
            r2 = build_engine(cfg, MockRunner(default=RunResult(text=text, cost_usd=0.0)), verifier2).run(
                max_ticks=1, approve=True
            )
            self.assertNotEqual(r2.checkpoint.stop_reason, "awaiting_human")
            self.assertGreater(r2.checkpoint.iteration, r1.checkpoint.iteration)


class TestEngineResume(unittest.TestCase):
    def test_redrives_in_flight_tick(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d, usd_ceiling=100, max_iterations=50)
            store = CheckpointStore(os.path.join(cfg.state.dir, "checkpoint.json"))
            # A tick that died mid-execution: iteration not advanced, in_flight set.
            store.save(Checkpoint(loop="t", iteration=0, in_flight_tick={"iteration": 0}))
            runner = MockRunner(default=RunResult(text="ok", cost_usd=0.0))
            verifier = FakeVerifier([VerifyResult(done=True, detail="green")])
            result = build_engine(cfg, runner, verifier).run(max_ticks=1)
            self.assertEqual(result.checkpoint.status, "done")
            self.assertIsNone(result.checkpoint.in_flight_tick)
            self.assertEqual(result.checkpoint.iteration, 1)


if __name__ == "__main__":
    unittest.main()
