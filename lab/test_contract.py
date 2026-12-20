import json
import unittest
from pathlib import Path

if __package__:
    from .measure_arm64 import ArmDevice, PACKAGE, phase
else:
    from measure_arm64 import ArmDevice, PACKAGE, phase


class SnapshotChecks(unittest.TestCase):
    def setUp(self):
        self.ready = dict(source=PACKAGE, pid=9, frame=20, api=21, scene="Sample",
                          width=1280, height=720, count=1, instance=55, label="Tokens: 7",
                          position={"x": 0.5}, active=True, quantity=7,
                          top="SampleButton", hit=True, interactable=True)

    def test_identity_and_freshness(self):
        ArmDevice.validate(self.ready, 9)
        for change in [dict(pid=5), dict(source="other"), dict(api=11), dict(frame=0),
                       dict(width=0), dict(count=2), dict(position={"x": float("nan")}),
                       dict(hit="false"), dict(label="Tokens: 9")]:
            with self.assertRaises(ValueError):
                ArmDevice.validate(dict(self.ready, **change), 9)
        with self.assertRaises(ValueError):
            ArmDevice.validate(self.ready, 9, self.ready)

    def test_button_transitions(self):
        old = self.ready["instance"]
        clicked = dict(self.ready, label="Tokens: 8", quantity=8)
        cases = [
            (self.ready, "ready"),
            (dict(clicked, top="Cover", hit=False), "covered"),
            (dict(clicked, interactable=False), "disabled"),
            (dict(clicked, count=0, active=False, instance=0, interactable=False, hit=False), "absent"),
            (dict(clicked, instance=61, hit=False, top=""), "pending_hit"),
            (dict(clicked, instance=61), "recreated"),
        ]
        for row, expected in cases:
            ArmDevice.validate(row, 9)
            self.assertEqual(phase(row, old), expected)
        with self.assertRaises(ValueError):
            phase(clicked, old)

    def test_missing_target_cannot_reuse_previous_flags(self):
        with self.assertRaises(ValueError):
            ArmDevice.validate(dict(self.ready, count=0), 9)

    def test_recorded_sample(self):
        capture = json.loads(Path(__file__).with_name("arm64-result.json").read_text("utf8"))
        rows = capture["first_sample_in_each_phase"]
        previous = None
        seen = []
        for row in rows:
            row["pid"] = 9  # Original PID deliberately omitted from the report.
            ArmDevice.validate(row, 9, previous)
            seen.append(phase(row, rows[0]["instance"]))
            previous = row
        self.assertEqual(seen, capture["summary"]["phases"])
        self.assertEqual(seen, ["ready", "covered", "disabled", "absent", "recreated"])
