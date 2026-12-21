"""Offline action guards and lifecycle. No device access."""
from copy import deepcopy
from unittest.mock import Mock

import pytest

from apas.auto_farm import (GRAIN, WHEAT, WheatRun, batch, grain_count, normalize, preflight,
                            receipt_key, wheat_work)
from lab.vulkan_layer.farm import BOX, HUB, HUD, HUT, MENU, Reader, collect_key, pages
from lab.vulkan_layer.test_farm import reward_snapshot, snapshot, text, warehouse


def test_hidden_zero_exp_preview_only():
    s = reward_snapshot()
    del s["tmp_texts"][3]
    with pytest.raises(ValueError):
        collect_key(s)
    s["farm"]["buildings"][1]["exp"] = 0
    assert collect_key(s)[-1] == 0
    s["tmp_texts"].append(text("pageHomeCropPet/moduleHomeExpPreview/Root/txt_expValue", "1", 7))
    with pytest.raises(ValueError):
        collect_key(s)


def test_changed_batch_or_stock_stops_before_tap(monkeypatch):
    r = Reader.__new__(Reader)
    r.tap = Mock()
    monkeypatch.setattr(r, "sample", reward_snapshot)
    with pytest.raises(ValueError, match="batch changed"):
        r.collect(expected_batch=(2, {100: 4}, 6))
    monkeypatch.setattr(r, "sample", warehouse)
    with pytest.raises(ValueError, match="stock changed"):
        r.wheat(expected_stock={})
    r.tap.assert_not_called()


def test_only_ignore_empty_transition_and_bake_time():
    s = dict(snapshot(), buttons=[], texts=[], buttons_truncated=False, graphics_truncated=False,
             texts_truncated=False, graphics=[text("pageCommonCutIn", "", 6),
                                              text("pageFps/BakeTime", "", 7)])
    assert not normalize(s)["graphics"]
    s["graphics"].append(text("pageCommonCutIn/overlay", "", 8))
    with pytest.raises(ValueError):
        normalize(s)
    s["graphics"] = [text("pageFps/popup", "", 9)]
    with pytest.raises(ValueError):
        normalize(s)


@pytest.mark.parametrize("change", [{"waterer": 0}, {"harvester": None}, {"planter": 0},
                                    {"queue": [{"item": WHEAT, "quantity": 1}]}])
def test_preserve_queue_and_require_staff(change):
    s = snapshot()
    s["farm"]["buildings"][1].update(change)
    with pytest.raises(ValueError):
        preflight(s, 2, True)


def test_initial_stock_budget_and_prior_claim_permission():
    s = reward_snapshot()
    with pytest.raises(ValueError):
        preflight(s, 2, False)
    preflight(s, 2, True)
    with pytest.raises(ValueError):
        preflight(s, 5, True)


def test_verify_receipt_source_totals_and_experience():
    s = snapshot()
    for idx, (name, value) in enumerate([("txt_Title", "收获物品"), ("txt_source", "耕作小屋"),
                                         ("txt_num", "5"), ("txt_addExp", "+16")]):
        s["tmp_texts"].append(dict(text("PageHomeReapRewards/"+name, value, 10+idx), name=name))
    assert receipt_key(s, (2, {GRAIN: 5}, 16)) == 10
    for wrong in [(2, {GRAIN: 4}, 16), (3, {GRAIN: 5}, 16), (2, {GRAIN: 5}, 17)]:
        with pytest.raises(ValueError):
            receipt_key(s, wrong)
    s["tmp_texts"][-3]["text"] = "牧场"
    with pytest.raises(ValueError):
        receipt_key(s, (2, {GRAIN: 5}, 16))


class Village:
    """Advance the crop on HUD reads. All other screens wait for explicit input."""

    def __init__(self):
        self.view = snapshot()
        self.current = HUD
        self.step = 0
        self.events = []
        self.off_by_one = False
        self.pending_only = False

    @property
    def hut(self):
        return self.view["farm"]["buildings"][1]

    def sample(self):
        if self.current == HUD and self.step:
            crop = self.view["farm"]["buildings"][0]["crop"]
            if self.step == 1:
                crop.update(state=2, effective=2, waterNum=60, finishTime=2000)
            elif self.step == 2:
                crop.update(state=3, effective=4)
            elif self.step == 3:
                for key in ("cropItem", "configId", "cropName"):
                    crop.pop(key)
                crop.update(seedId=0, effective=0, state=0, finishTime=0)
                if not self.pending_only:
                    self.hut.update(pending=[dict(item=GRAIN, quantity=5)], exp=16)
            self.step += 1
        for k in ("generation", "frame", "monotonic_ms"):
            self.view[k] += 1
        s = deepcopy(self.view)
        s["tmp_texts"] = [text(page+"/root", "", i+1) for i, page in enumerate(sorted(self.current))]
        return s

    def visit(self):
        assert self.current == HUD
        self.current = HUT

    def navigate(self, target):
        assert (self.current, target) in [(HUT, BOX), (HUB, HUT)]
        self.current = target
        return self.sample()

    def wheat(self, observe, *, expected_stock):
        assert self.current == BOX
        assert self.view["farm"]["bag"][0]["quantity"] == expected_stock[WHEAT]
        self.events.append("seed")
        self.view["farm"]["bag"][0]["quantity"] -= 1 + self.off_by_one
        self.hut.update(queue=[dict(item=WHEAT, quantity=1)])
        observe(self.sample())
        self.hut.update(queue=[])
        self.view["farm"]["buildings"][0]["crop"].update(
            seedId=1, configId=1, cropItem=1, cropName="金麦", grade=1, effective=1, state=1,
            stateStartTime=1000, finishTime=0, waterNum=0)
        self.step = 1
        return dict(result="planted", slot=1)

    def collect(self, *, expected_batch):
        assert self.current == HUT and batch(self.sample()) == expected_batch
        self.events.append("claim")
        self.hut.update(pending=[], exp=0)
        self.current = HUT | {"PageHomeReapRewards"}
        self.step = 0

    def close(self, page, *, receipt=None, known=None):
        assert self.current == page
        if receipt:
            self.current = HUT
        else:
            self.current = next(target for src, target in
                                [(BOX, HUT), (HUT, HUB), (HUB, MENU), (MENU, HUD)] if page == src)
        return 55


@pytest.fixture
def village(monkeypatch):
    monkeypatch.setattr("apas.auto_farm.time.sleep", lambda _: None)
    monkeypatch.setattr("apas.auto_farm.time.monotonic", iter(range(10000)).__next__)
    r = Village()
    job = WheatRun(r, log=Mock())
    job.close = r.close
    return r, job


def test_two_rounds_must_alternate_with_verified_claims(village):
    r, job = village
    job.run(2)
    assert r.events == ["seed", "claim", "seed", "claim"]
    assert job.collected == 10 and pages(r.sample()) == HUD
    assert r.view["farm"]["bag"][0]["quantity"] == 3


def test_start_with_in_field_high_grade_then_seed_once(village):
    r, job = village
    job.allow = True
    r.view["farm"]["buildings"][0]["crop"].update(
        seedId=2, configId=2, cropItem=1, cropName="金麦", grade=2, effective=2, state=2,
        stateStartTime=900, finishTime=1300, waterNum=60)
    visit = r.visit

    def start():
        if not r.events:
            r.step = 1
        visit()

    r.visit = start
    job.run(2)
    assert r.events == ["claim", "seed", "claim"]
    assert r.view["farm"]["bag"][0]["quantity"] == 4
    job.log.assert_called_with("completed", rounds=2, wheat=10, used=1)


def test_continue_automatically_returned_seed_without_second_deposit(village):
    r, job = village
    read = r.sample

    def step():
        if r.current == HUD and r.hut["queue"]:
            r.view["farm"]["buildings"][0]["crop"].update(
                seedId=2, configId=2, cropItem=1, cropName="金麦", grade=2,
                effective=1, state=1, stateStartTime=1000, finishTime=0)
            r.step = 1
            r.hut["queue"] = []
        s = read()
        if r.events == ["seed"] and r.hut["pending"]:
            r.hut.update(queue=[dict(item=WHEAT+1, quantity=1)],
                         pending=[dict(item=GRAIN+1, quantity=5)])
            s["farm"]["buildings"][1] = deepcopy(r.hut)
        return s

    r.sample = step
    job.run(2)
    assert r.events == ["seed", "claim", "claim"]
    assert job.collected == 10
    assert r.view["farm"]["bag"][0]["quantity"] == 4


@pytest.mark.parametrize("field", ["pending_only", "off_by_one"])
def test_never_resubmit_when_evidence_is_missing(village, field):
    r, job = village
    setattr(r, field, True)
    with pytest.raises(ValueError):
        job.run(2)
    assert r.events == ["seed"]


def test_no_automatic_collection_of_foreign_batch(village):
    r, job = village
    with pytest.raises(ValueError, match="mixed batch"):
        job.claim((2, {GRAIN: 5, 1720002: 3}, 16))
    assert r.events == []


def test_returned_seed_and_upgraded_grain_are_separate():
    s = snapshot()
    crop, hut = s["farm"]["buildings"]
    hut.update(queue=[dict(item=WHEAT+1, quantity=1)],
               pending=[dict(item=GRAIN+1, quantity=5), dict(item=402000, quantity=54)])
    assert grain_count(batch(s)[1]) == 5
    assert wheat_work(s) == (WHEAT+1, None)
    with pytest.raises(ValueError):
        preflight(s, 2, True)
    preflight(s, 2, True, continuation=True)
    crop["crop"].update(seedId=2, configId=2, cropItem=1, cropName="金麦", grade=2, effective=2,
                        state=2, stateStartTime=900, finishTime=1300)
    with pytest.raises(ValueError, match="ambiguous"):
        wheat_work(s)
    hut["queue"] = []
    assert wheat_work(s) == (WHEAT+1, 1)


@pytest.mark.parametrize("item,qty", [(WHEAT, 2), (WHEAT+5, 1), (WHEAT, 0)])
def test_no_adoption_of_other_seed_or_large_queue(item, qty):
    s = snapshot()
    s["farm"]["buildings"][1]["queue"] = [dict(item=item, quantity=qty)]
    with pytest.raises(ValueError):
        preflight(s, 1, True, continuation=True)


def test_stalled_auto_seed_gets_one_read_only_recheck(village):
    r, job = village
    r.hut["queue"] = [dict(item=WHEAT+1, quantity=1)]
    fresh = Village()
    fresh.view["farm"]["buildings"][0]["crop"].update(
        seedId=2, configId=2, cropItem=1, cropName="金麦", grade=2, effective=2, state=2,
        stateStartTime=900, finishTime=1300)
    job.reopen = Mock(return_value=fresh)
    s, slot = job.await_seed(WHEAT+1)
    job.reopen.assert_called_once_with()
    assert slot == 1 and wheat_work(s) == (WHEAT+1, 1)
    assert not r.events and not fresh.events


def test_never_reopen_twice_or_reseed_after_timeout(village):
    r, job = village
    r.hut["queue"] = [dict(item=WHEAT+1, quantity=1)]
    job.reopen = Mock(return_value=r)
    with pytest.raises(ValueError, match="queue stalled"):
        job.await_seed(WHEAT+1)
    job.reopen.assert_called_once_with()
    assert not r.events


def test_reopen_rejects_changed_inventory(village):
    r, job = village
    r.hut["queue"] = [dict(item=WHEAT+1, quantity=1)]
    fresh = Village()
    fresh.view["farm"]["bag"][1]["quantity"] -= 1
    job.reopen = Mock(return_value=fresh)
    with pytest.raises(ValueError, match="state changed"):
        job.await_seed(WHEAT+1)
    assert not r.events and not fresh.events
