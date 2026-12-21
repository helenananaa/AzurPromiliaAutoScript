"""Translation contract only. Does not require a third-party checkout or a device."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from .apc_replay import source, translate
from .test_farm import snapshot


class TranslationTests(unittest.TestCase):
    def setUp(self):
        self.farm = snapshot()["farm"]
        self.row = self.farm["bag"][0]
        self.farm["bag"] = [self.row]
        self.row.update(size=[2, 2], allowed=[1, 3], cropItem=1)
        self.seed = type("Seed", (), dict(id=1, star=1, crop_id=1, crop="金麦", seed_item=310001,
                                          size=(2, 2), field_types=(1, 3), regrow_seconds=0))()
        self.lookup = {310001: self.seed}

    def test_queue_preserves_same_item_in_two_slots(self):
        self.farm["buildings"][1]["queue"] = [dict(item=310001, quantity=n) for n in (2, 1)]
        stock, queue, omitted = translate(self.farm, self.lookup, {})
        self.assertEqual(stock, {self.seed: 5})
        self.assertEqual(queue, [(self.seed, 2), (self.seed, 1)])
        self.assertFalse(omitted)

    def test_zero_item_tree_is_identified_but_never_planned(self):
        tree = SimpleNamespace(id=83, star=1, crop_id=14, crop="因子果树", seed_item=0,
                               size=(4, 4), field_types=(3,), regrow_seconds=86400)
        self.row.update(item=310970, cropItem=14, configId=83, cropName=tree.crop,
                        size=[4, 4], allowed=[3])
        self.assertEqual(translate(self.farm, {}, {83: tree}), ({}, [], {310970: 5}))
        self.farm["buildings"][1]["queue"] = [dict(item=310970, quantity=1)]
        with self.assertRaises(ValueError):
            translate(self.farm, {}, {83: tree})

    def test_changed_metadata_stops_translation(self):
        for bad in (dict(item=700), dict(configId=9), dict(grade=3), dict(allowed=[]),
                    dict(size=[4, 4]), dict(cropName="丰盈玉米"), dict(cropItem=10)):
            self.farm["bag"] = [dict(self.row, **bad)]
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                translate(self.farm, self.lookup, {1: self.seed})

    def test_reject_changed_source(self):
        with patch.object(Path, "read_bytes", return_value=b"unexpected source"):
            with self.assertRaisesRegex(ValueError, "unreviewed"):
                source(Path("."), "tasks/home/farm.py")
