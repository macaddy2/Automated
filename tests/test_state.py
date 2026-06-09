import os
import subprocess
import tempfile
import unittest

from automated.state import git_state
from automated.state.checkpoint import Checkpoint, CheckpointStore


class TestCheckpoint(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            store = CheckpointStore(os.path.join(d, "sub", "checkpoint.json"))
            cp = Checkpoint(loop="t", iteration=3, cumulative_usd=1.25, claude_session_id="s1")
            cp.add_tokens({"input_tokens": 100, "output_tokens": 40})
            store.save(cp)
            loaded = store.load()
            self.assertEqual(loaded.iteration, 3)
            self.assertEqual(loaded.cumulative_usd, 1.25)
            self.assertEqual(loaded.cumulative_tokens["input_tokens"], 100)

    def test_add_tokens_accumulates(self):
        cp = Checkpoint(loop="t")
        cp.add_tokens({"input_tokens": 10, "output_tokens": 5})
        cp.add_tokens({"input_tokens": 7})
        self.assertEqual(cp.cumulative_tokens["input_tokens"], 17)
        self.assertEqual(cp.cumulative_tokens["output_tokens"], 5)


class TestTreeHash(unittest.TestCase):
    def _init_repo(self, d):
        subprocess.run(["git", "-C", d, "init", "-q"], check=True)

    def test_hash_changes_on_real_edit_but_ignores_volatile(self):
        with tempfile.TemporaryDirectory() as d:
            self._init_repo(d)
            with open(os.path.join(d, "code.py"), "w") as fh:
                fh.write("x = 1\n")
            h1 = git_state.tree_hash(d, ignore=[".automated", ".automated/*"])

            # A change under a volatile/ignored path must NOT change the hash.
            os.makedirs(os.path.join(d, ".automated", "loop"), exist_ok=True)
            with open(os.path.join(d, ".automated", "loop", "checkpoint.json"), "w") as fh:
                fh.write('{"iteration": 1}')
            h2 = git_state.tree_hash(d, ignore=[".automated", ".automated/*"])
            self.assertEqual(h1, h2)

            # A real source edit MUST change the hash.
            with open(os.path.join(d, "code.py"), "w") as fh:
                fh.write("x = 2\n")
            h3 = git_state.tree_hash(d, ignore=[".automated", ".automated/*"])
            self.assertNotEqual(h1, h3)


if __name__ == "__main__":
    unittest.main()
