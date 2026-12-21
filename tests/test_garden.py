"""Offline scheduled farming regressions. No ADB connection."""
import copy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from apas.console import device_views
from apas.garden import GROUPS, HOME_TASKS, SEEDS, Strategy, decide, materials
from apas.garden_actions import ScheduledReader, available, delta, deposit, dialog, strip
from apas.observer import project
from apas.preferences import configure, schema
from apas.tasks import TITLES
from autoscript.hub import ConsoleHub
from autoscript.scheduler import MASTER, Result, TaskPlan
from autoscript.settings import SettingsStore
from lab.vulkan_layer.test_farm import snapshot, text, warehouse

CORN = 310006
RULE = Strategy("manual", CORN, 3, 8, True)


def box():
    s = warehouse()
    s["graphics"] = []
    s["farm"]["bag"][5].update(quantity=10, size=[2, 2], allowed=[1, 3])
    for i in range(9):
        row = s["tmp_texts"][-9+i]
        row["text"] = str(s["farm"]["bag"][i]["quantity"])
        x = row["pivot720"][0]
        s["graphics"].append(text("pageHomeCropBox/cellIconHomeBag(Clone)/button", "", 150+i, [x, 620]))
    return s


def card(s, n):
    prefix = "pageHomeCropBox/board/nodeNumberTip/offset/"
    s["tmp_texts"].extend([
        text(prefix+"moduleSolidBtnMiddle/animroot/text", "存入", 200, [773, 514]),
        text(prefix+"tex_seedName", "普通丰盈玉米种子", 201),
        text(prefix+"moduleSelectNumGreyNewMobile/inputNum/txt_num", f"{n}\u200b", 202)])
    s["graphics"].append(text(prefix+"moduleSelectNumGreyNewMobile/BtnAdd", "", 210, [835, 465]))
    return s


def test_seed_metadata_and_policy():
    s = box()
    assert len(SEEDS) == 52
    assert available(s, RULE) == (1, 6)  # only one free synthetic field
    f = project(s["farm"])
    f["plots"] *= 4
    assert decide(f, RULE).count == 2
    assert decide(f, Strategy("joint", CORN, 3, 8, True)).count == 0
    f["stock"][5]["quantity"] = 8
    assert decide(f, RULE).count == 0
    f["stock"][5]["quantity"] = 50
    assert decide(f, RULE).count == 3
    f["queue"] = [{"item": CORN, "quantity": 1}]
    assert decide(f, RULE).count == 0
    f["queue"] = []
    f["plots"][0]["crop"] = {"name": "丰盈玉米", "remaining": 30}
    assert decide(f, RULE).review == 30


def test_only_claim_what_is_confirmed():
    before = box()
    after = copy.deepcopy(before)
    assert delta(before, after, RULE, 2, 6) is None
    after["farm"]["bag"][5]["quantity"] = 8
    plot, hut = after["farm"]["buildings"]
    assert delta(before, after, RULE, 2, 6) is None
    hut["queue"] = [{"item": CORN, "quantity": 2}]
    assert delta(before, after, RULE, 2, 6) == (0, 2)
    hut["queue"][0]["quantity"] -= 1
    plot["crop"].update(grade=1, cropName="丰盈玉米", seedId=6, configId=6,
                        effective=1, state=1, stateStartTime=0, finishTime=0)
    assert delta(before, after, RULE, 2, 6) == (1, 1)
    after["farm"]["bag"][5]["quantity"] -= 1
    with pytest.raises(ValueError):
        delta(before, after, RULE, 2, 6)


def test_item_mapping_validates_card_names_and_scroll():
    s = box()
    assert strip(s)[0] == 0
    s["farm"]["bag"].insert(0, dict(s["farm"]["bag"][0], item=310100, quantity=99))
    assert strip(s)[0] == 1
    s["farm"]["bag"].extend(copy.deepcopy(s["farm"]["bag"]))
    with pytest.raises(ValueError, match="ambiguous"):
        strip(s)
    s = card(box(), 2)
    assert dialog(s, RULE) == (2, (835, 465), (773, 514))
    s["tmp_texts"][-2]["text"] = "优质丰盈玉米种子"
    with pytest.raises(ValueError):
        dialog(s, RULE)


def test_deposit_confirms_quantity_and_never_resubmits(monkeypatch):
    monkeypatch.setattr("apas.garden_actions.time.sleep", lambda _: None)
    initial = box()
    initial["farm"]["buildings"].append(dict(initial["farm"]["buildings"][0], grid=16, slot=3))
    initial["farm"].update(sceneFields=2, kind15=2)
    snapshots = [initial]*3 + [card(copy.deepcopy(initial), 1)]*2 + [card(copy.deepcopy(initial), 2)]*2
    r = Mock()
    def reads():
        for i, s in enumerate(snapshots + [initial]*24):
            yield dict(s, generation=i+1, frame=i+1, monotonic_ms=1000*i)
    r.sample.side_effect = reads()
    with pytest.raises(ValueError, match="unconfirmed"):
        deposit(r, RULE)
    assert [call.args for call in r.tap.call_args_list] == [(775, 620), (835, 465), (773, 514)]


@pytest.mark.parametrize("value", ["", "01", 1, False, "-1", "12.0", "13", "2e2", "１２"])
def test_batch_validation_is_atomic(value):
    store = SettingsStore(schema(True, True))
    with pytest.raises(ValueError):
        store.save(store.revision, [{"path": "AutoFarm.Strategy.Seed", "value": "310006"},
                                    {"path": "AutoFarm.Strategy.Batch", "value": value}])
    assert store.values["AutoFarm.Strategy.Seed"] == "310001"


def test_legacy_plan_upgrade_and_interruption(tmp_path):
    path = tmp_path / "memory.apas.tasks"
    store = SettingsStore(schema(True, True))
    store.values[MASTER] = True
    old = TaskPlan(store, TITLES, lambda _: Result(True, "ok"), path=path)
    for _ in TITLES:
        old.tick()
    store.values["AutoFarm.Scheduler.Enable"] = True

    def restart(execute):
        return TaskPlan(store, {**TITLES, **HOME_TASKS}, execute, previous=TITLES,
                        groups=GROUPS, guarded=["AutoFarm"], path=path)
    def interrupted(_):
        raise KeyboardInterrupt
    task = restart(interrupted)
    assert len(task.history) == 3
    with pytest.raises(KeyboardInterrupt):
        task.tick()
    recovered = restart(Mock())
    assert recovered.records["AutoFarm"]["failures"] == 3
    recovered.tick()
    recovered.execute.assert_not_called()


def test_device_preview_and_joint_mode_cannot_send_input(monkeypatch):
    action = Mock()
    monkeypatch.setattr("apas.garden_actions.dispatch", action)
    (d,) = device_views(["synthetic"], "unused")
    d.snapshot = lambda: SimpleNamespace(payload={"farm": project(box()["farm"])})
    hub = configure(ConsoleHub([d]))
    assert not d.plan.guarded
    assert d.plan.store.values["AutoFarm.Strategy.Mode"] == "joint"
    d.plan.store.values["AutoFarm.Strategy.Mode"] = "manual"
    assert "预演" in d.plan.execute("AutoFarm").detail
    assert not d.plan.config["AutoFarm"]["Scheduler"]["Enable"]
    d.driver = SimpleNamespace(farm_actions=True)
    hub = configure(ConsoleHub([d]))
    assert hub.mode == "automation"
    d.plan.store.values["AutoFarm.Strategy.Mode"] = "joint"
    assert "缺少生产观测" in d.plan.execute("AutoFarm").detail
    action.assert_not_called()


def test_production_subtracts_queue_and_in_field():
    v = schema(True, True).defaults
    v.update({"HomeProduction.Materials.Seed": str(CORN), "HomeProduction.Materials.Orders": "10",
              "HomeProduction.Materials.Cost": "2", "HomeProduction.Materials.Stock": "3"})
    f = project(box()["farm"])
    f["queue"] = [{"item": CORN+2, "quantity": 2}]
    f["plots"][0]["crop"] = {"name": "丰盈玉米"}
    assert "还需播种 2 颗" in materials(f, v)


def test_paused_task_cannot_submit(monkeypatch):
    r = ScheduledReader.__new__(ScheduledReader)
    r.driver = SimpleNamespace(farm_actions=True)
    r.guard = Mock()
    r.store = SimpleNamespace(values={MASTER: False})
    with pytest.raises(ValueError, match="stopped"):
        r._input("tap 100 200")
