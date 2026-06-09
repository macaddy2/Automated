import tempfile
import unittest

from automated.runner.base import parse_agent_signal
from automated.strategies.base import options_from_config, parse_interval
from automated.strategies.continuous_work import ContinuousWorkStrategy
from automated.strategies.interval_poller import IntervalPollerStrategy
from automated.state.checkpoint import Checkpoint
from automated.strategies.base import TickContext
from tests.helpers import make_config


def tick_ctx(cfg):
    return TickContext(config=cfg, runner=None, checkpoint=Checkpoint(loop=cfg.name), workdir=".")


class TestStrategies(unittest.TestCase):
    def test_continuous_work_prompt_includes_goal(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d)
            prompt = ContinuousWorkStrategy().build_prompt(tick_ctx(cfg))
            self.assertIn("reach the goal", prompt)
            self.assertTrue(ContinuousWorkStrategy().stop_on_verify)

    def test_interval_poller_does_not_stop_on_verify(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d, strategy="interval_poller")
            cfg.strategy.interval = "30s"
            s = IntervalPollerStrategy()
            self.assertFalse(s.stop_on_verify)
            self.assertEqual(s.post_tick_delay_seconds(tick_ctx(cfg)), 30.0)

    def test_options_use_safe_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = make_config(d)
            opts = options_from_config(cfg, resume_session="abc")
            self.assertEqual(opts.permission_mode, "dontAsk")
            self.assertEqual(opts.resume, "abc")
            self.assertIn("automated-signal", opts.system_prompt)


class TestParsing(unittest.TestCase):
    def test_parse_interval(self):
        self.assertEqual(parse_interval("5m"), 300)
        self.assertEqual(parse_interval("2h"), 7200)
        self.assertEqual(parse_interval("45"), 45)
        with self.assertRaises(ValueError):
            parse_interval("soon")

    def test_parse_agent_signal(self):
        text = 'noise <automated-signal>{"progress_made": true, "intent": "merge"}</automated-signal> more'
        sig = parse_agent_signal(text)
        self.assertTrue(sig["progress_made"])
        self.assertEqual(sig["intent"], "merge")
        self.assertEqual(parse_agent_signal("no signal here"), {})
        self.assertEqual(parse_agent_signal("<automated-signal>not json</automated-signal>"), {})


if __name__ == "__main__":
    unittest.main()
