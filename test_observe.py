import unittest
from unittest.mock import patch

from events import AIM, FLOW, VISIBILITY, Event, Tags, parse
from observe import audit, recent, watch

OPEN = VISIBILITY + "UITag page=pageBigMap, active=True, count=1, cached=Visible, frame=52"
CLOSE = VISIBILITY + "UITag page=pageBigMap, active=False, count=0, cached=Hidden, frame=85"
READY = VISIBILITY + "SceneReady scene=unity_test_art, cached=Visible, uiCount=0, suspend=0, frame=91"
START = FLOW + "[LogTag.FLOW : [GameFlow]]场景内传送流程开始"
DONE = FLOW + "[LogTag.FLOW : [GameFlow]]场景内传送流程流程完成"


def record(ms, message):
    return f"[12:00:00.{ms:03d}][1]{message}\n"


def live(us, msg=OPEN):
    return f"  1700000000.{us:06d}  42  52 I Unity   : {msg}\n"


class ObserverTests(unittest.TestCase):
    def test_open_close(self):
        tags = Tags()
        tags.feed(parse(OPEN))
        self.assertEqual(tags.pages, {"pageBigMap"})
        tags.feed(parse(CLOSE))
        self.assertEqual(tags.pages, set())

    def test_partial_stack_is_unknown(self):
        tags = Tags()
        tags.feed(Event("open", "pageBag", 3, 2))
        self.assertIsNone(tags.pages)

    def test_inconsistency_discards_tags(self):
        for bad in [parse(OPEN), Event("close", "pageBag", 61, 0),
                    Event("world_visible", frame=61, count=0),
                    Event("open", "pageHero", 10, 2), parse(OPEN + " extra")]:
            tags = Tags()
            tags.feed(parse(OPEN))
            tags.feed(bad)
            self.assertIsNone(tags.pages)
            self.assertEqual(tags.conflicts, 1)

    def test_drop_unrelated_text(self):
        self.assertIsNone(parse("error " + OPEN))
        self.assertEqual(parse(OPEN + " private").kind, "unknown_format")
        self.assertNotIn("private", str(audit([record(1, OPEN + " private")])))

    def test_intent_not_result(self):
        self.assertEqual(parse(AIM + "[TryEnter]: 实例激活中，执行退出").kind,
                         "aim_exit_requested")
        self.assertEqual(parse(AIM + "[Enter]: CanKiboAim 不满足，进入被拒绝").kind,
                         "aim_rejected")

    def test_device_time_window_and_pid(self):
        data = live(1) + live(2) + live(2).replace(" 42 ", " 43 ") + live(3)
        rows = list(recent(data, "42", 1700000000000001, 1700000000000002))
        self.assertEqual(rows, [(1700000000000002, parse(OPEN))])

    def test_history_files_are_independent(self):
        report = audit([record(1, OPEN), record(2, CLOSE)])
        self.assertEqual(report["files_ending_with_tags"], 1)
        self.assertEqual(report["conflicts"], 1)

    def test_scene_ready_not_complete(self):
        data = record(1, START) + record(11, READY)
        report = audit([data, record(21, DONE)])
        self.assertFalse(report["ready_to_completion_ms"])
        self.assertEqual(report["anomalies"]["unfinished_teleport"], 1)
        report = audit([data + record(31, DONE)])
        self.assertEqual(report["ready_to_completion_ms"]["teleport"]["median"], 20)

    def test_pid_change_aborts_before_emit(self):
        with patch("observe.session", side_effect=["42", "43"]), \
             patch("observe.clock_us", side_effect=[1700000000000000, 1700000000000010]), \
             patch("observe.time.sleep"), patch("observe.emit") as emit:
            with self.assertRaisesRegex(ValueError, "process changed"):
                watch(lambda _: live(1), 1)
            emit.assert_called_once_with(status="watching", tags=None)

    def test_expiry(self):
        base = 1700000000000000
        stamps = [base + n for n in (0, 400000, 450000, 1600000, 1700000, 2300000, 2400000)]
        with patch("observe.session", return_value="42"), \
             patch("observe.clock_us", side_effect=stamps), \
             patch("observe.time.monotonic", side_effect=[0, 0, 0, .4, .5, .5, 1.6, 1.7, 1.7, 2.3, 3]), \
             patch("observe.time.sleep"), patch("observe.emit") as emit:
            watch(lambda _: live(1), 3)
            emit.assert_any_call(status="expired", tags=None)
            self.assertEqual(sum("event" in c.kwargs for c in emit.call_args_list), 1)


if __name__ == "__main__":
    unittest.main()
