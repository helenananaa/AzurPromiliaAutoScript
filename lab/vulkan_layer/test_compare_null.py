from pathlib import Path
import unittest
import json

from lab.vulkan_layer.compare_null import window, read_rows

HERE = Path(__file__).parent / "null-results-20261220"


class NullWindows(unittest.TestCase):
    def test_android_presentation_controls(self):
        for prefix in ("control", "realstable", "control4"):
            stats = json.loads((HERE / (prefix + "-sf.json")).read_text("utf8"))
            self.assertGreater(stats["valid"], 0)
        for file in ("world-surface", "cold-map-surface", "small-sf", "small-map-sf", "small-after-sf"):
            stats = json.loads((HERE / (file + ".json")).read_text("utf8"))
            self.assertEqual(stats["rows"], 129)
            self.assertEqual(stats["valid"], 0)

    def test_controls(self):
        for name, cap in (("realstable", None), ("stable4", None), ("cold30", 30), ("cold30-stable", 30),
                          ("warm10", 10), ("low10", 10)):
            result = window(read_rows(HERE / (name + ".jsonl")))
            self.assertEqual(result["cap"], cap)
            self.assertGreater(result["draws"], 0)
            if cap:
                self.assertGreater(result["removed_buffers"], 0)
                self.assertEqual(result["skipped"], result["draws"])
            else:
                self.assertEqual(result["skipped"], 0)

    def test_reject_bad_measurements(self):
        for target, key, value in (("render", "fps_limit", 7), ("render", "skipped", 0),
                                   ("render", "present_errors", 1), ("render", "image_to_buffer", 1),
                                   ("", "map", 8), ("", "sample_ms", 0), ("", "tmp_truncated", True)):
            rows = read_rows(HERE / "low10.jsonl")
            row = rows[4]
            (row[target] if target else row)[key] = value
            with self.assertRaises(ValueError):
                window(rows)

    def test_4gib(self):
        for name, cap in (("small", 12), ("smallstable", 12), ("small5", 5)):
            values = window(read_rows(HERE / (name + ".jsonl")))
            self.assertEqual(values["cap"], cap)
            self.assertAlmostEqual(values["loop_hz"], cap, delta=0.2)
            self.assertLess(values["snapshot_ms"], 1100)
        flow = read_rows(HERE / "small-flow.jsonl")
        for fps in (5, 12):
            rows = [r for r in flow if r["render"]["fps_limit"] == fps]
            self.assertIn(9, [r["map"] for r in rows])
            self.assertEqual([rows[0]["map"], rows[-1]["map"]], [0, 0])
            self.assertTrue(all(r["hp"] and r["tasks"] and r["error_count"] == 0 for r in rows))
            self.assertTrue(all(r["gen"] < s["gen"] and r["present"] < s["present"]
                                for r, s in zip(rows, rows[1:])))

    def test_world_and_map(self):
        for name in ("progress", "cold-progress"):
            rows = read_rows(HERE / (name + ".jsonl"))
            self.assertTrue(any(r["login"] for r in rows))
            self.assertTrue(any(r["loading"] for r in rows))
            states = []
            for r in rows:
                if not r["hp"] or r["loading"]:
                    continue
                self.assertEqual(r["error_count"], 0)
                self.assertEqual(r["render"]["present_errors"], 0)
                self.assertEqual(r["render"]["backend"], "null_trial")
                if r["map"]:
                    self.assertIn("世界地图", r["mapLabels"])
                if not states or states[-1] != bool(r["map"]):
                    states.append(bool(r["map"]))
            self.assertEqual(states, [False, True, False] if name == "progress"
                             else [False, True, False, True, False])
