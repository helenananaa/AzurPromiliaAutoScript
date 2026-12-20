"""Offline contract tests using synthetic home and UI data. No ADB required."""
import copy
import unittest
from unittest.mock import patch
from .farm import (Reader, show, check_read, collect_key, wheat_key, deposit_key, EMPTY_REWARD,
                   wheat_change, ready_to_collect, pages, navigation_key, HUB, HUT)
from .farm_report import report


def text(path, value, identity, point=None):
    return dict(path="[UI Root]/" + path, text=value, active=True, hierarchy=True,
                instance_id=identity, pivot720=point)


def snapshot():
    crop = dict(seedId=0, effective=0, state=0, mainSlot=0)
    field = dict(field=1, house=0, kind=15, slot=1, grid=14, block=1, worker=0, status=1, crop=crop)
    hut = dict(field=0, house=1, kind=16, slot=2, grid=15, block=1, status=1, exp=0,
               queue=[], pending=[], planter=1, waterer=1, harvester=1)
    bag = [dict(item=310001+i, type=3, quantity=n, configId=i+1, seed=1,
                cropName="金麦" if i < 5 else "丰盈玉米", grade=i % 5 + 1)
           for i, n in enumerate([5, 2, 7, 1, 4, 1, 3, 2, 8])]
    farm = dict(schema=1, inHome=1, server=1000, initialized=0, hasStore=1, hasBag=1,
                buildings=[field, hut], sceneFields=1, kind15=1, kind19=0, kind16=1, kind54=0, bag=bag)
    return dict(schema="apas.observer/v1", pid=42, sampled_tid=8, main_thread=True,
                ready=True, generation=20, frame=100, monotonic_ms=5000, error_count=0, farm=farm,
                render=dict(skip=True, backend="null_trial", draws=100, skipped=100, present_errors=0),
                tmp_texts_truncated=False, tmp_texts=[
                    text("pageMainCity/module_home/txt_level", "30", 1),
                    text("pageHomeCropPet/moduleStationBuildingTop/root/txt_buildingName", "耕作小屋", 2)])


def reward_snapshot():
    s = snapshot()
    s["farm"]["buildings"][1].update(pending=[dict(item=100, quantity=4)], exp=5)
    s["tmp_texts"].extend([
        text("pageHomeCropPet/cellHomeCropReward(Clone)/txt_num", "4", 3),
        text("pageHomeCropPet/moduleHomeExpPreview/Root/txt_expValue", "5", 4),
        text("pageHomeCropPet/rewardBoxModule/Content/HarvestStates/TipsRoot/tex_reward", "一键收取", 5)])
    return s


def stale_snapshot():
    s = reward_snapshot()
    s["tmp_texts"][2:] = [text("pageHomeCropPet/moduleHomeRewardPanel/tabGroup_reward/2/on/tex_condition",
                               EMPTY_REWARD, 6)]
    return s


def sequence(*rows):
    for i, row in enumerate(rows):
        row.update(generation=i+1, frame=100+10*i, monotonic_ms=1000*i)
    return rows


def warehouse():
    s = snapshot()
    ui = s["tmp_texts"]
    ui.append(text("pageHomeCropBox/board/content/txt_title", "种子仓库", 3))
    for i in range(12):
        ui.append(text("pageHomeCropBox/cellIconHomeBox(Clone)/empty/txt_index", str(i), 10+i))
    for i, item in enumerate(s["farm"]["bag"]):
        ui.append(text("pageHomeCropBox/cellIconHomeBag(Clone)/count", str(item["quantity"]),
                       100+i, [round(123+i*130.4), 663]))
    return s


class FarmTests(unittest.TestCase):
    def test_uncertain_data_is_not_empty(self):
        for change in ({"truncated": True}, {"inHome": 0}, {"bag": None}, {"sceneFields": 2},
                       {"hasBag": 0}, {"kind19": 2}, {"server": 0}):
            with self.assertRaises(ValueError):
                show(dict(snapshot()["farm"], **change))
        self.assertEqual(show(snapshot()["farm"])["no_seed"], 1)

    def test_fresh_null_snapshot_only(self):
        s = snapshot()
        check_read(s, 42, 5.5)
        for change in ({"ready": False}, {"main_thread": False}, {"pid": 43},
                       {"monotonic_ms": 3000}, {"error_count": 1}, {"render": {}}):
            with self.assertRaises(ValueError):
                check_read(dict(s, **change), 42, 5.5)

    def test_stage_clock(self):
        f = snapshot()["farm"]
        c = f["buildings"][0]["crop"]
        c.update(seedId=1, configId=1, state=1, effective=1, stateStartTime=950, finishTime=0)
        self.assertIsNone(show(f)["crops"][0]["remaining_s"])
        c.update(state=2, effective=2, finishTime=1250, preTime=200)
        self.assertEqual(show(f)["crops"][0]["stage_pct"], 50)
        self.assertEqual(show(f)["crops"][0]["remaining_s"], 250)
        c.update(state=3, effective=3, stateStartTime=900, finishTime=1100)
        self.assertEqual(show(f)["crops"][0]["stage_pct"], 50)
        f["server"] = 1110
        self.assertEqual(show(f)["mature"], 0)
        c["effective"] = 4
        self.assertEqual(show(f)["mature"], 1)

    def test_block_unverified_collection(self):
        s = reward_snapshot()
        self.assertEqual(collect_key(s)[2], {100: 4})
        for change in ({"tmp_texts_truncated": True},
                       {"graphics": [text("PageHomeReapRewards/board", "", 9)]},
                       {"farm": snapshot()["farm"]}):
            with self.assertRaises(ValueError):
                collect_key(dict(s, **change))
        s["tmp_texts"][2]["text"] = "9"
        with self.assertRaises(ValueError):
            collect_key(s)

    @patch("time.sleep")
    def test_exactly_one_click_on_timeout(self, sleep):
        a = reward_snapshot()
        reader = Reader.__new__(Reader)
        b = dict(a, generation=21, frame=110, monotonic_ms=6000)
        with patch.object(reader, "sample", side_effect=[a, b]+[dict(a, generation=22)]*6), \
                patch.object(reader, "tap") as tap:
            with self.assertRaises(ValueError):
                reader.collect()
            tap.assert_called_once()

    def test_seed_guards(self):
        s = warehouse()
        wheat_key(s)
        prefix = "pageHomeCropBox/board/nodeNumberTip/offset/"
        s["tmp_texts"].extend([
            text(prefix+"tex_seedName", "普通金麦种子", 200),
            text(prefix+"moduleSelectNumGreyNewMobile/inputNum/txt_num", "1\u200b", 201),
            text(prefix+"moduleSolidBtnMiddle/animroot/text", "存入", 202, [450, 380])])
        self.assertEqual(deposit_key(s)[1], (450, 380))
        for idx, change in ((-1, {"pivot720": None}), (-2, {"text": "10"}), (-3, {"text": "完美金麦种子"}),
                            (-4, {"pivot720": [55, 310]}), (-1, {"active": False})):
            bad = copy.deepcopy(s)
            bad["tmp_texts"][idx].update(change)
            with self.assertRaises(ValueError):
                deposit_key(bad)

    def test_queue_and_plant_are_different(self):
        a = snapshot()["farm"]
        b = copy.deepcopy(a)
        b["bag"][0]["quantity"] -= 1
        field, hut = b["buildings"]
        hut["queue"] = [dict(item=310001, quantity=1)]
        self.assertEqual(wheat_change(a,b), ("queued", None))
        hut["queue"] = []
        self.assertEqual(wheat_change(a,b), ("in_transit", None))
        field["crop"].update(seedId=1, configId=1, effective=1, cropName="金麦",
                             state=1, stateStartTime=1000, finishTime=0)
        self.assertEqual(wheat_change(a,b), ("planted", 1))
        b["bag"][1]["quantity"] -= 1
        with self.assertRaises(ValueError):
            wheat_change(a,b)

    def test_page_root_and_moving_control(self):
        s = snapshot()
        s["tmp_texts"] = [s["tmp_texts"][0], text("pageHomeCenterNew/pageTitle", "家园中枢", 2),
                          text("pageHomeCenterNew/plantBtn/btn_root/title/txt_title", "耕作小屋",
                               31, [720, 610])]
        self.assertEqual(pages(s), HUB)
        with self.assertRaises(ValueError):
            navigation_key(s, HUT)
        s["tmp_texts"][-1]["pivot720"] = [754, 660]
        self.assertEqual(navigation_key(s, HUT), (31, 754, 625))
        s["tmp_texts"].append(text("PageHomeReapRewards/tip", "收获物品", 5))
        with self.assertRaises(ValueError):
            navigation_key(s, HUT)

    @patch("time.sleep")
    def test_wait_for_pending_and_confirmation(self, sleep):
        reader = Reader.__new__(Reader)
        rows = sequence(snapshot(), reward_snapshot(), reward_snapshot(), snapshot())
        self.assertFalse(ready_to_collect(rows[0]))
        self.assertTrue(ready_to_collect(rows[1]))
        with patch.object(reader, "sample", side_effect=rows), patch.object(reader, "tap") as tap:
            self.assertEqual(reader.collect(wait=5)["result"], "pending_cleared")
            tap.assert_called_once_with(1000, 648)

    @patch("time.sleep")
    def test_refresh_stale_view_once(self, sleep):
        reader = Reader.__new__(Reader)
        hub = snapshot()
        hub["tmp_texts"][1] = text("pageHomeCenterNew/plantBtn/btn_root/title/txt_title",
                                   "耕作小屋", 9, [754, 660])
        rows = sequence(snapshot(), *(stale_snapshot() for _ in range(3)),
                        *(copy.deepcopy(hub) for _ in range(4)),
                        *(reward_snapshot() for _ in range(3)), snapshot())
        with patch.object(reader, "sample", side_effect=rows), patch.object(reader, "tap") as tap:
            self.assertEqual(reader.collect(wait=30)["previous"], {100: 4})
            self.assertEqual([call.args for call in tap.call_args_list],
                             [(1237, 38), (754, 625), (1000, 648)])

    @patch("time.sleep")
    def test_refresh_requires_same_batch(self, sleep):
        reader = Reader.__new__(Reader)
        for after in (reward_snapshot(), stale_snapshot()):
            old, new = sequence(stale_snapshot(), after)
            new["farm"]["buildings"][1]["slot"] = 3
            with patch.object(reader, "sample", return_value=old), patch.object(reader, "tap") as tap, \
                    patch.object(reader, "navigate", side_effect=[None, new]) as nav:
                with self.assertRaises(ValueError):
                    reader.collect()
                self.assertEqual(nav.call_count, 2)
                tap.assert_not_called()

    def test_no_refresh_under_overlay_or_inconsistent_labels(self):
        for extra in (text("PageHomeReapRewards/tip", "收获物品", 7),
                      text("pageHomeCropPet/cellHomeCropReward(Clone)/txt_num", "4", 7)):
            s = stale_snapshot()
            s["tmp_texts"].append(extra)
            with self.assertRaises(ValueError):
                navigation_key(s, HUB)

    @patch("time.sleep")
    def test_no_tap_when_wait_stalls(self, sleep):
        reader = Reader.__new__(Reader)
        with patch.object(reader, "sample", return_value=snapshot()), patch.object(reader, "tap") as tap:
            with self.assertRaisesRegex(ValueError, "stale"):
                reader.collect(wait=5)
            tap.assert_not_called()

    def test_report_contains_no_raw_ui(self):
        s = snapshot()
        s["farm"]["bag"][0]["cropName"] = "<sample>"
        html = report(s["farm"])
        self.assertIn("&lt;sample&gt;", html)
        self.assertNotIn("[UI Root]", html)
        self.assertEqual(html.count("<button "), 1)
