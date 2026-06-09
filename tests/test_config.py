import os
import tempfile
import unittest

from automated.config import ConfigError, load_config, parse_config


class TestConfig(unittest.TestCase):
    def test_minimal_valid(self):
        cfg = parse_config(
            {
                "name": "x",
                "goal": "do it",
                "verifier": {"type": "shell", "command": "true"},
                "guardrails": {"budget": {"usd_ceiling": 1.0}},
            }
        )
        self.assertEqual(cfg.name, "x")
        self.assertEqual(cfg.runner.permission_mode, "dontAsk")  # safe default, not bypass

    def test_missing_verifier_command_rejected(self):
        with self.assertRaises(ConfigError):
            parse_config({"name": "x", "goal": "g", "guardrails": {"budget": {"usd_ceiling": 1}}})

    def test_missing_budget_rejected(self):
        with self.assertRaises(ConfigError):
            parse_config(
                {"name": "x", "goal": "g", "verifier": {"type": "shell", "command": "true"}}
            )

    def test_zero_budget_rejected(self):
        with self.assertRaises(ConfigError):
            parse_config(
                {
                    "name": "x",
                    "goal": "g",
                    "verifier": {"type": "shell", "command": "true"},
                    "guardrails": {"budget": {"usd_ceiling": 0}},
                }
            )

    def test_unknown_field_rejected(self):
        with self.assertRaises(ConfigError):
            parse_config(
                {
                    "name": "x",
                    "goal": "g",
                    "nope": 1,
                    "verifier": {"type": "shell", "command": "true"},
                    "guardrails": {"budget": {"usd_ceiling": 1}},
                }
            )

    def test_bad_permission_mode_rejected(self):
        with self.assertRaises(ConfigError):
            parse_config(
                {
                    "name": "x",
                    "goal": "g",
                    "runner": {"permission_mode": "yolo"},
                    "verifier": {"type": "shell", "command": "true"},
                    "guardrails": {"budget": {"usd_ceiling": 1}},
                }
            )

    def test_llm_judge_requires_rubric(self):
        with self.assertRaises(ConfigError):
            parse_config(
                {
                    "name": "x",
                    "goal": "g",
                    "verifier": {"type": "llm_judge"},
                    "guardrails": {"budget": {"usd_ceiling": 1}},
                }
            )

    def test_shipped_loops_are_valid(self):
        loops_dir = os.path.join(os.path.dirname(__file__), "..", "loops")
        for fn in os.listdir(loops_dir):
            if fn.endswith((".yaml", ".yml")):
                load_config(os.path.join(loops_dir, fn))  # must not raise


if __name__ == "__main__":
    unittest.main()
