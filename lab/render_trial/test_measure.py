import json
from pathlib import Path
import unittest

from lab.render_trial.measure import analyse


def load(n=2):
    path = Path(__file__).with_name(f"run{n}.jsonl")
    return [json.loads(line) for line in path.read_text("utf8").splitlines()]


class ReplayTests(unittest.TestCase):
    def test_three_trials(self):
        for n, samples, draws, frames in ((2, 85, 573, 176), (3, 84, 606, 187), (4, 85, 573, 176)):
            report = analyse(load(n))
            self.assertEqual(report["samples"], samples)
            window = report["windows"]["skip"]
            self.assertEqual(window["skipped"], draws)
            self.assertEqual(window["presents"], frames)
            self.assertEqual(window["pixels"], ["0c192c"])
            self.assertEqual(report["observer"]["phases"], report["phases"])

    def test_reject_stale_observer_when_sample_is_live(self):
        rows = load()
        for r in rows[1:]:
            r["observer"] = rows[0]["observer"]
        with self.assertRaisesRegex(ValueError, "stale observer"):
            analyse(rows)

    def test_reject_observer_with_wrong_tokens(self):
        rows = load()
        for r in rows:
            for t in r["observer"]["texts"]:
                if t["text"] == "Tokens: 8":
                    t["text"] = "Tokens: 9"
        with self.assertRaisesRegex(ValueError, "quantity"):
            analyse(rows)

    def test_reject_unchanged_pixel(self):
        rows = load()
        for r in rows:
            r["pixel"] = 0x107777
        with self.assertRaisesRegex(ValueError, "pixel"):
            analyse(rows)

    def test_reject_forwarded_draws(self):
        rows = load()
        for r in rows:
            r["skipped"] = 0
        with self.assertRaisesRegex(ValueError, "forwarding"):
            analyse(rows)

    def test_reject_failed_present_and_partial_results(self):
        for key in ("failures", "error_count", "buttons_truncated"):
            rows = load()
            r = rows[30]
            (r if key == "failures" else r["observer"])[key] = 1
            with self.assertRaises(ValueError):
                analyse(rows)
