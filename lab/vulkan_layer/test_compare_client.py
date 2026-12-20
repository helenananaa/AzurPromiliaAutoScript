import json
from pathlib import Path
import unittest

from lab.vulkan_layer.compare_client import summary


def capture(name):
    path = Path(__file__).parent / "results-20261220" / (name + ".jsonl")
    return [json.loads(line) for line in path.read_text("utf8").splitlines()]


class ClientTrialTests(unittest.TestCase):
    def test_same_cadence_windows(self):
        for name, count in (("active", 164878), ("repeat", 137672), ("idle", 48590)):
            s = summary(capture(name))
            self.assertEqual(s["skip"]["skipped"], count)
            for control in ("before", "after"):
                self.assertLess(s["skip"]["gpu_median"], s[control]["gpu_median"])
                self.assertEqual(s[control]["skipped"], 0)

    def test_exclude_mixed_cadence(self):
        with self.assertRaisesRegex(ValueError, "mixed frame rates"):
            summary(capture("compare"))

    def test_unreliable_readings(self):
        for change in ({"sample_ms": 0}, {"tmp_truncated": True}, {"map": 2}, {"errors": 1}):
            rows = capture("active")
            rows[9].update(change)
            with self.assertRaises(ValueError):
                summary(rows)

    def test_map_round_trip(self):
        rows = capture("map")
        skip = [r for r in rows if r["render"]["skip"]]
        self.assertEqual([r["map"] for r in skip], [0, 9, 9, 0, 0])
        self.assertTrue(all(r["error_count"] == r["render"]["present_errors"] == 0 for r in rows))
        self.assertEqual(len({r["tid"] for r in rows}), 1)
        self.assertIn("世界地图", skip[1]["mapLabels"])
        for a, b in zip(skip, skip[1:]):
            self.assertGreater(b["gen"], a["gen"])
            draws = b["render"]["draws"] - a["render"]["draws"]
            self.assertGreater(draws, 0)
            self.assertEqual(draws, b["render"]["skipped"] - a["render"]["skipped"])
        self.assertFalse(rows[-1]["render"]["skip"])
