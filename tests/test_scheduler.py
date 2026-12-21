"""APAS scheduler tests using fake time, synthetic observer data and the real local queue."""

import json
from datetime import datetime, timedelta
from threading import Event, Thread
from unittest.mock import patch

import pytest

from apas.console import device_views
from apas.demo import sample_farm
from .home_fixtures import mixed
from apas.observer import project
from apas.preferences import HomeSettings, configure, schema
from apas.tasks import TITLES, inspect_home
from autoscript.agent.demo import Clock
from autoscript.files import ConsoleError
from autoscript.hub import ConsoleHub, Snapshot
from autoscript.scheduler import MASTER, TZ, Result, TaskPlan, get_next_task, task_delay
from autoscript.scheduler_contract import (
    SCHEDULER_FIELDS,
    validate_alas_scheduler_config,
)

ENABLE = "HomeCheck.Scheduler.Enable"


def make(clock, execute=lambda name: Result(True, name), path=None):
    store = HomeSettings(schema(False, True))
    return TaskPlan(store, TITLES, execute, clock=clock, path=path)


def save(plan, **options):
    plan.store.save(plan.store.revision, [{"path": k, "value": v} for k, v in options.items()])
    plan.changed()


def test_six_field_contract_and_priority():
    clock = Clock()
    plan = make(clock)
    assert all(set(item["Scheduler"]) == set(SCHEDULER_FIELDS) for item in plan.config.values())
    now = datetime.fromtimestamp(clock(), TZ)
    plan.config["HutReview"]["Scheduler"]["NextRun"] = now - timedelta(hours=1)
    pending, waiting = get_next_task(plan.config, now)
    assert [t.command for t in pending] == list(TITLES) and not waiting
    for i in range(3):
        plan.tick()
    assert plan.status()["phase"] == "waiting"
    assert len(plan.history) == 3
    for _ in range(20):
        plan.tick()
    assert len(plan.history) == 3
    clock.now += 60
    plan.tick()
    assert plan.history[-1]["name"] == "HomeCheck"


@pytest.mark.parametrize(
    "key,value",
    [
        ("Enable", 1),
        ("NextRun", "tomorrow"),
        ("Command", "Unknown"),
        ("SuccessInterval", "0"),
        ("FailureInterval", "-1"),
        ("ServerUpdate", "25:01"),
        ("Extra", False),
    ],
)
def test_reject_invalid_contract(key, value):
    plan = make(Clock())
    plan.config["HomeCheck"]["Scheduler"][key] = value
    with pytest.raises(ConsoleError):
        validate_alas_scheduler_config(plan.config)


def test_nearest_time_failure_delay_and_real_maturity():
    clock = Clock()
    task = validate_alas_scheduler_config(make(clock).config)[0]
    before = datetime(2026, 12, 21, 23, 59, 54, tzinfo=TZ)
    assert task_delay(task, Result(True, "passed"), before) == before + timedelta(seconds=6)
    assert task_delay(task, Result(False, "unknown", 1), before) == before + timedelta(minutes=1)
    farm = project(sample_farm(clock()))
    farm["plots"] = [farm["plots"][0]]
    farm["plots"][0]["crop"]["remaining"] = 0
    result = inspect_home("CropReview", Snapshot("running", "", {"farm": farm}))
    assert not result.success and result.review_in is None
    farm["plots"][0]["crop"]["remaining"] = 3
    result = inspect_home("CropReview", Snapshot("running", "", {"farm": farm}))
    assert "成熟 0" in result.detail and result.review_in == 5
    assert task_delay(task, result, before) == before + timedelta(seconds=5)
    assert not inspect_home("HomeCheck", Snapshot("unknown", "")).success
    farm["workers"][0] = None
    assert not inspect_home("HutReview", Snapshot("running", "", {"farm": farm})).success


def test_partial_failure_and_manual_recovery():
    clock = Clock()

    def evaluate(name):
        if name == "HomeCheck":
            raise OSError("private device name")
        return Result(True, name)

    plan = make(clock, evaluate)
    for _ in range(3):
        for _ in range(3):
            plan.tick()
        clock.now += 60
    assert "private" not in json.dumps(plan.status())
    assert plan.records["HomeCheck"]["failures"] == 3
    plan.tick()
    assert plan.history[-1]["name"] == "CropReview"
    save(plan, **{MASTER: False})
    clock.now += 1000
    plan.tick()
    assert plan.status()["phase"] == "paused"
    save(plan, **{MASTER: True})
    assert not plan.config["HomeCheck"]["Scheduler"]["Enable"]
    save(plan, **{"HomeCheck.Scheduler.FailureInterval": "10"})
    assert not plan.config["HomeCheck"]["Scheduler"]["Enable"]
    save(plan, **{ENABLE: False})
    save(plan, **{ENABLE: True})
    assert plan.config["HomeCheck"]["Scheduler"]["Enable"]


def test_pause_and_config_change_during_task():
    entered, release = Event(), Event()

    def evaluate(name):
        entered.set()
        release.wait(5)
        return Result(True, name)

    clock = Clock()
    plan = make(clock, evaluate)
    thread = Thread(target=plan.tick)
    thread.start()
    try:
        assert entered.wait(3)
        assert plan.status()["current"] == "HomeCheck"
        plan.tick()
        save(plan, **{MASTER: False, "HomeCheck.Scheduler.SuccessInterval": "10"})
        assert not plan.history
    finally:
        release.set()
        thread.join(3)
    assert not thread.is_alive() and len(plan.history) == 1
    assert plan.status()["phase"] == "paused"
    assert plan.records["HomeCheck"]["due"] == clock()
    assert not plan.tick() and len(plan.history) == 1


def test_restart_preserves_deadlines_and_rejects_corruption(tmp_path):
    path = tmp_path / "plan.tasks"
    clock = Clock()
    plan = make(clock, path=path)
    for _ in range(3):
        plan.tick()
    clock.now += 10
    resumed = make(clock, path=path)
    resumed.tick()
    assert resumed.status() == plan.status()
    changed = json.loads(path.read_text("utf8"))
    changed["history"][0]["success"] = False
    path.write_text(json.dumps(changed), encoding="utf8")
    with pytest.raises(ConsoleError):
        make(clock, path=path)


def test_storage_error_stops_dispatch(tmp_path):
    plan = make(Clock(), path=tmp_path / "plan.tasks")
    with patch("autoscript.scheduler.atomic_json", side_effect=OSError("private")):
        plan.tick()
    plan.tick()
    assert len(plan.history) == 1
    assert plan.status()["phase"] == "error"
    assert plan.status()["next_run"] is None


def test_slots_control_dispatch_and_wake(tmp_path):
    clock = Clock()
    views, node = mixed(tmp_path, clock=clock)
    hub = configure(ConsoleHub(views, node=node, demo=True))

    def switch(value):
        hub.config(
            0, {"revision": hub.config(0)["revision"], "changes": [{"path": MASTER, "value": value}]}
        )

    with node.open():
        node.tick()
        for _ in range(10):
            assert not hub.read(0)["view"]["schedule"]["history"]
        clock.now += 1
        node.tick()
        assert not hub.read(1)["view"]["schedule"]["history"]
        switch(False)
        clock.now += 1
        node.tick()
        assert node.records["A"].phase == "paused"
        assert len(hub.read(0)["view"]["schedule"]["history"]) == 1
        switch(True)
        for _ in range(95):
            clock.now += 1
            node.tick()
            assert node.used <= 1
        assert [r["name"] for r in hub.read(0)["view"]["schedule"]["history"]] == ["HomeCheck"]
        assert hub.read(1)["view"]["schedule"]["history"]
        assert hub.read(2)["view"]["schedule"] is None


def test_device_opt_in_and_profile_isolation(tmp_path):
    instances = device_views(["hidden-serial", "second"], "adb")
    hub = configure(ConsoleHub(instances), tmp_path)
    plan = hub.channels[0].plan
    assert plan.status()["phase"] == "paused"
    plan.tick()
    assert not plan.history
    hub.config(0, {"revision": hub.config(0)["revision"], "changes": [{"path": MASTER, "value": True}]})
    plan.tick()
    assert not plan.history[-1]["success"]
    assert not hub.channels[1].plan.enabled
    assert "hidden-serial" not in json.dumps(hub.read(0))
    restored = configure(ConsoleHub(device_views(["hidden-serial"], "adb")), tmp_path)
    assert restored.channels[0].plan.history == plan.history


def test_confirmed_transitions_and_backoff():
    from apas.tasks import FarmChanges

    clock = Clock()
    plan = make(clock)
    for _ in range(3):
        plan.tick()
    changes = FarmChanges()
    farm = project(sample_farm(clock()))
    for _ in range(2):
        changes.observe(farm, plan)
    farm["plots"][0]["crop"]["state"] = 4
    farm["pending"] = []
    changes.observe(farm, plan)
    assert plan.status()["phase"] == "waiting"
    changes.observe(farm, plan)
    assert [r["name"] for r in plan.status()["tasks"] if r["state"] == "pending"] == [
        "CropReview",
        "HutReview",
    ]
    plan.execute = lambda _: Result(False, "未核实")
    plan.tick()
    assert not plan.task_call("CropReview")
    plan.tick()
    changes.observe(farm, plan)
    assert plan.status()["phase"] == "waiting"
    save(plan, **{MASTER: False})
    assert not plan.task_call("HomeCheck")


def test_throttled_tasks_and_single_instance_sleep(tmp_path):
    clock = Clock()
    views, node = mixed(tmp_path, clock=clock)
    hub = configure(ConsoleHub(views, node=node, demo=True))
    with node.open():
        for _ in range(12):
            node.tick()
            clock.now += 1
        assert node.records["A"].phase == "sleeping"
        hub.config(
            0, {"revision": hub.config(0)["revision"], "changes": [{"path": MASTER, "value": False}]}
        )
        assert node.records["A"].phase == "paused"
        hub.config(
            0, {"revision": hub.config(0)["revision"], "changes": [{"path": MASTER, "value": True}]}
        )
        assert node.records["A"].phase == "queued"
        before = len(hub.channels[0].plan.history)
        for _ in range(15):
            node.tick()
            clock.now += 1
        assert len(hub.channels[0].plan.history) == before


def test_live_loop_uses_validated_snapshots_and_no_inputs(tmp_path):
    from lab.vulkan_layer.test_farm import snapshot

    (device,) = device_views(["private-device"], "unused")
    hub = configure(ConsoleHub([device]), tmp_path)
    save(device.plan, **{MASTER: True})
    clock = Clock()
    device.plan.clock = clock
    device._clock = clock
    # Persisted deadlines are UTC; move the test clock forward to this plan.
    clock.now = max(row["due"] for row in device.plan.records.values()) + 1
    samples = []
    for i in range(7):
        row = snapshot()
        row.update(generation=20 + i, frame=100 + i, monotonic_ms=5000 + i * 1000)
        row["farm"]["server"] += i
        if i >= 4:
            row["farm"]["buildings"][1].update(pending=[{"item": 400001, "quantity": 3}], exp=7)
        samples.append(row)
    count = 0

    def wait(delay):
        nonlocal count
        assert delay == 2
        count += 1
        clock.now += delay
        if count == 5:
            assert len(device.plan.history) == 1
        if count >= 7:
            device._stop.set()

    def shell(cmd):
        if cmd.startswith("pidof"):
            return "42"
        assert cmd.startswith("cat /proc/uptime")
        return f"{5.5 + count} 0\n42\ncom.manjuu.promilia/com.unity3d.player.UnityPlayerActivity"

    with (
        patch("lab.vulkan_layer.farm.Reader.tap") as tap,
        patch("lab.vulkan_layer.farm.Reader.shell", side_effect=shell),
        patch("lab.vulkan_layer.farm.read_snapshot", side_effect=samples) as read,
        patch.object(device._stop, "wait", side_effect=wait),
    ):
        device._run()
    assert read.call_count == 7
    tap.assert_not_called()
    history = hub.read(0)["view"]["schedule"]["history"]
    assert len(history) == 2 and history[0]["name"] == "HomeCheck"
    assert all(row["success"] for row in history)
    assert "校准" in history[0]["detail"]
    assert hub.read(0)["view"]["payload"]["farm"]["pending"][0]["quantity"] == 3


def test_persisted_pause_does_not_take_slot_at_startup(tmp_path):
    clock = Clock()
    for run in range(2):
        views, node = mixed(tmp_path / str(run), clock=clock)
        hub = configure(ConsoleHub(views, node=node, demo=True), tmp_path / "prefs")
        with node.open():
            if not run:
                hub.config(
                    0,
                    {
                        "revision": hub.config(0)["revision"],
                        "changes": [{"path": MASTER, "value": False}],
                    },
                )
            node.tick()
            assert node.records["A"].phase == "paused" and node.records["B"].token
