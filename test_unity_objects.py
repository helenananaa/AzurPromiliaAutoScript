import unittest

from unity_objects import connection_keys, script_parts, validate_tree


def link(i):
    return {"m_PathID": i, "m_FileID": 0}


def node(owner, parent, *children):
    return {"m_GameObject": link(owner), "m_Father": link(parent),
            "m_Children": [link(c) for c in children]}


class SerializedSceneTests(unittest.TestCase):
    def test_matching_tree(self):
        scene = {10: node(1, 0, 11), 11: node(2, 10), 12: node(3, 0)}
        self.assertEqual(validate_tree(scene, {1, 2, 3}), 2)

    def test_reject_incomplete_or_inconsistent_graph(self):
        for scene in [
            {10: node(1, 0), 11: node(1, 0)},
            {10: node(1, 11, 11), 11: node(2, 10, 10)},
            {10: node(1, 0, 11), 11: node(2, 0)},
            {10: node(1, 0, 11, 11), 11: node(2, 10)},
        ]:
            with self.assertRaises(ValueError):
                validate_tree(scene, {1, 2})

    def test_external_reference_is_not_local(self):
        scene = {10: node(1, 0, 11), 11: node(2, 10)}
        scene[10]["m_Children"][0]["m_FileID"] = 1
        with self.assertRaises(ValueError):
            validate_tree(scene, {1, 2})

    def test_split_order(self):
        parts = [f"globalgamemanagers.assets.split{i}" for i in range(12)]
        self.assertEqual(script_parts(sorted(parts)), parts)
        for invalid in [[], parts[1:], parts[:3] + parts[4:]]:
            with self.assertRaises(ValueError):
                script_parts(invalid)

    def test_only_return_player_key_names(self):
        config = b"player-connection-ip=private\nwait-for-native-debugger=0\nother=private"
        self.assertEqual(connection_keys(config), ["player-connection-ip"])
        self.assertEqual(connection_keys(b"wait-for-native-debugger=0"), [])


if __name__ == "__main__":
    unittest.main()
