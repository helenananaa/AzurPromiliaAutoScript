import unittest

from runtime_views import ACTIVITY, PACKAGE, accessibility, presentations, sample, surface_name


class RuntimeViewsTests(unittest.TestCase):
    layer = f"a01 SurfaceView[{ACTIVITY}](BLAST)#12"
    tree = f'<hierarchy><node package="{PACKAGE}" content-desc="Game view"/></hierarchy>'

    def test_only_game_leaf(self):
        result = accessibility(self.tree)
        self.assertTrue(result["only_game_leaf"])
        self.assertEqual(result["game_descendants"], 0)

    def test_virtual_child_is_detected_without_text_retention(self):
        xml = self.tree.replace('/></hierarchy>', '><node package="' + PACKAGE +
                               '" clickable="true" text="private"/></node></hierarchy>')
        result = accessibility(xml)
        self.assertFalse(result["only_game_leaf"])
        self.assertEqual(result["game_descendants"], 1)
        self.assertEqual(result["clickable"], 1)
        self.assertNotIn("private", str(result))

    def test_missing_or_foreign_tree_is_not_empty_state(self):
        for xml in ["", "<hierarchy></hierarchy>", self.tree.replace(PACKAGE, "other")]:
            with self.assertRaises(ValueError):
                accessibility(xml)

    def test_layer_is_exact_and_unique(self):
        self.assertEqual(surface_name("RequestedLayerState{" + self.layer + " parentId=4}"), self.layer)
        for text in [self.layer.replace(PACKAGE, "other"), self.layer + "\n" + self.layer + "3"]:
            with self.assertRaises(ValueError):
                surface_name(text)

    def test_presentations_ignore_empty_pending_and_duplicate(self):
        self.assertEqual(presentations("16666666\n1 22 3\n0 0 0\n5 22 4\n0 9223372036854775807 0"), {22})
        with self.assertRaises(ValueError):
            presentations("0 0 0")

    def test_process_change_invalidates_window(self):
        pids = iter(["42", "43"])
        def run(cmd):
            if cmd.startswith("pidof"):
                return next(pids)
            if cmd == "dumpsys activity activities":
                return "topResumedActivity= " + ACTIVITY
            if cmd.endswith("--list"):
                return self.layer
            if "--latency" in cmd:
                return "1 2 3"
            if cmd.startswith("uiautomator"):
                return self.tree
            if cmd.startswith("dumpsys activity "):
                return "ACTIVITY " + ACTIVITY + "\nView Hierarchy:"
            return ""
        with self.assertRaisesRegex(ValueError, "process or surface"):
            sample(run)
