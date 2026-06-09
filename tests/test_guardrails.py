import unittest

from automated.guardrails.base import GuardrailContext
from automated.guardrails.budget import BudgetGuard
from automated.guardrails.human_gate import HumanGate
from automated.guardrails.iterations import IterationGuard
from automated.guardrails.progress import ProgressGuard
from automated.state.checkpoint import Checkpoint


def ctx(cp, **kw):
    return GuardrailContext(checkpoint=cp, **kw)


class TestBudget(unittest.TestCase):
    def test_remaining_and_stop(self):
        g = BudgetGuard(usd_ceiling=1.0)
        self.assertAlmostEqual(g.remaining_usd(0.4), 0.6)
        cp = Checkpoint(loop="t", cumulative_usd=0.4)
        self.assertFalse(g.evaluate(ctx(cp)).stop)
        cp.cumulative_usd = 1.0
        self.assertTrue(g.evaluate(ctx(cp)).stop)

    def test_native_exhaustion_stops(self):
        g = BudgetGuard(usd_ceiling=10.0)
        cp = Checkpoint(loop="t", cumulative_usd=0.1)
        self.assertTrue(g.evaluate(ctx(cp, budget_exhausted=True)).stop)

    def test_token_ceiling(self):
        g = BudgetGuard(usd_ceiling=100.0, token_ceiling=1000)
        cp = Checkpoint(loop="t", cumulative_tokens={"input_tokens": 600, "output_tokens": 500})
        self.assertTrue(g.evaluate(ctx(cp)).stop)


class TestIterations(unittest.TestCase):
    def test_stops_at_limit(self):
        g = IterationGuard(3)
        self.assertFalse(g.evaluate(ctx(Checkpoint(loop="t", iteration=2))).stop)
        self.assertTrue(g.evaluate(ctx(Checkpoint(loop="t", iteration=3))).stop)


class TestProgress(unittest.TestCase):
    def test_tree_change_is_progress(self):
        g = ProgressGuard(ticks=2)
        cp = Checkpoint(loop="t", last_tree_hash="aaa")
        self.assertTrue(g.made_progress(ctx(cp, new_tree_hash="bbb")))
        self.assertFalse(g.made_progress(ctx(cp, new_tree_hash="aaa")))

    def test_signal_improvement_is_progress(self):
        g = ProgressGuard(ticks=2)
        cp = Checkpoint(loop="t", last_signal={"value": 3}, last_tree_hash="a")
        self.assertTrue(g.made_progress(ctx(cp, new_tree_hash="a", new_signal={"value": 2})))
        self.assertFalse(g.made_progress(ctx(cp, new_tree_hash="a", new_signal={"value": 3})))

    def test_agent_flag_is_progress(self):
        g = ProgressGuard(ticks=2)
        cp = Checkpoint(loop="t", last_tree_hash="a")
        self.assertTrue(g.made_progress(ctx(cp, new_tree_hash="a", progress_made=True)))

    def test_trips_only_after_n_stale(self):
        g = ProgressGuard(ticks=2)
        self.assertFalse(g.evaluate(ctx(Checkpoint(loop="t", stale_ticks=1))).stop)
        self.assertTrue(g.evaluate(ctx(Checkpoint(loop="t", stale_ticks=2))).stop)

    def test_disabled_when_zero(self):
        g = ProgressGuard(ticks=0)
        self.assertFalse(g.evaluate(ctx(Checkpoint(loop="t", stale_ticks=99))).stop)


class TestHumanGate(unittest.TestCase):
    def test_gated_intent_stops(self):
        g = HumanGate(["merge"])
        self.assertTrue(g.evaluate(ctx(Checkpoint(loop="t"), intent="merge")).stop)
        self.assertFalse(g.evaluate(ctx(Checkpoint(loop="t"), intent="comment")).stop)
        self.assertFalse(g.evaluate(ctx(Checkpoint(loop="t"), intent=None)).stop)


if __name__ == "__main__":
    unittest.main()
