import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from strategy import COINS, mppm_gamma10, target_weights, trend_score  # noqa: E402
from bind import nonce  # noqa: E402


class StrategyTests(unittest.TestCase):
    def test_uptrend_scores_positive_downtrend_negative(self):
        up = [100.0 * (1.002 ** i) for i in range(60)]
        down = [100.0 * (0.998 ** i) for i in range(60)]
        self.assertGreater(trend_score(up), 0.002)
        self.assertLess(trend_score(down), 0)

    def test_short_history_is_cash(self):
        self.assertEqual(trend_score([100.0] * 10), 0.0)

    def test_weights_capped_and_long_only(self):
        w = target_weights({c: 0.05 for c in COINS}, 0.0, 300)
        self.assertLessEqual(sum(w.values()), 0.30 + 1e-9)
        self.assertTrue(all(0 <= x <= 0.10 + 1e-9 for x in w.values()))

    def test_split_lock_and_stop_flatten(self):
        scores = {c: 0.05 for c in COINS}
        self.assertTrue(all(v == 0 for v in target_weights(scores, 0.004, 300).values()))
        self.assertTrue(all(v == 0 for v in target_weights(scores, -0.003, 300).values()))

    def test_flatten_before_split_end(self):
        scores = {c: 0.05 for c in COINS}
        self.assertTrue(all(v == 0 for v in target_weights(scores, 0.0, 5).values()))

    def test_mppm_signs(self):
        self.assertGreater(mppm_gamma10([0.004, 0.004]), 0)
        self.assertLess(mppm_gamma10([-0.004, 0.004]), mppm_gamma10([0.0, 0.0]))
        self.assertEqual(mppm_gamma10([-1.0]), -100.0)

    def test_bind_nonce_shape(self):
        n = nonce("acct", "agt_x")
        self.assertRegex(n, r"^mf1:[a-z2-7]{40}$")
        self.assertEqual(n, nonce("acct", "agt_x"))

    def test_main_copies_predicted_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, MAKEFUN_OUTPUT_DIR=tmp)
            subprocess.run([sys.executable, str(ROOT / "main.py")],
                           env=env, check=True, capture_output=True)
            copied = json.loads((Path(tmp) / "PREDICTED.json").read_text())
            self.assertEqual(copied["handle"], "petir-split-lock")
            self.assertIn("signature", copied["receipt"])

    def test_stdlib_only(self):
        allowed = {"__future__", "base64", "datetime", "hashlib", "json",
                   "math", "os", "pathlib", "shutil", "sys", "time",
                   "urllib", "strategy"}
        for name in ("main.py", "bot.py", "bind.py", "strategy.py"):
            for line in (ROOT / name).read_text().splitlines():
                if line.startswith(("import ", "from ")):
                    mod = line.split()[1].split(".")[0]
                    self.assertIn(mod, allowed, f"{name}: {line}")


if __name__ == "__main__":
    unittest.main()
