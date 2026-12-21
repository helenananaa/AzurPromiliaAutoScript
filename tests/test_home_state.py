"""No games or network: deterministic clocks, synthetic snapshots and the pinned local solver."""

from copy import deepcopy
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from autoscript.agent.demo import Clock
from autoscript.files import ConsoleError
from autoscript.hub import ConsoleHub
from autoscript.server import create_app
from apas import joint_assets
from apas.demo import sample_farm
from apas.home_state import HomeClock, crop_seconds, jobs, simulate
from apas.observer import LiveInstance, project
from apas.preferences import HomeSettings, configure, schema
from apas.tasks import TITLES
from apas.garden import HOME_TASKS
from autoscript.scheduler import Result, TaskPlan

META = {
    "seedItems": {"310001": 1, "310006": 6},
    "seedPolicies": {k: {"needsWater": True, "fieldTypes": [1, 3]} for k in ("1", "6")},
    "seedCycles": {"1": {"seconds": 900}, "6": {"seconds": 1800}},
    "stages": {"900": [300, 600]},
    "farmTechnology": [[20081, 500], [22047, 500]],
    "laborSatiety": {str(n): [720, 1] for n in (1001, 1002, 1003)},
}


def empty():
    farm = project(sample_farm(1800000000))
    farm["plots"] = [dict(farm["plots"][0], crop=None)]
    farm["queue"] = [{"item": 310001, "quantity": 1}, {"item": 310006, "quantity": 2}]
    farm["pending"] = []
    return farm


def test_fifo_replant_with_real_tech_flooring_and_no_mutation():
    f = empty()
    f["economy"]["tech"].extend([[20081, 1], [22047, 1]])
    original = deepcopy(f)
    assert crop_seconds([301, 601], technology=1000) == 810
    initial = simulate(f, 0, META)
    assert initial["queue"] == 3 and initial["plots"][0]["state"] == "empty"
    planted = simulate(f, 1, META)
    assert planted["plots"][0]["remaining"] == 809
    assert planted["queue"] == 2 and planted["counts"]["watered"] == 1
    again = simulate(f, 811, META)
    assert again["plots"][0]["name"] == "丰盈玉米" and again["queue"] == 1
    final = simulate(f, 2500, META)
    assert final["queue"] == 0 and final["counts"] == dict(harvested=2, planted=3, watered=3)
    assert final["exhausted"] == 0 and f == original
    assert jobs(f, META)[1]["hourly"] == 5


def test_worker_and_timer_uncertainty_never_consume_backpack():
    f = empty()
    f["workers"][0] = None
    assert simulate(f, 500, META)["queue"] == 3
    f["workers"] = [1, 0, 1]
    assert simulate(f, 1500, META)["plots"][0]["state"] == "dry"
    f["workers"] = [1, 1, 0]
    assert simulate(f, 1500, META)["plots"][0]["state"] == "ripe"
    f["queue"][0]["item"] = 999
    assert simulate(f, 500, META)["queue"] == 3
    f["plots"] = project(sample_farm(1800000000))["plots"][:1]
    f["plots"][0]["crop"]["remaining"] = 0
    assert simulate(f, 60, META)["plots"][0]["state"] == "unknown"
    f["plots"][0]["crop"]["remaining"] = 10
    assert simulate(f, 9, META)["plots"][0]["remaining"] == 1
    assert simulate(f, 10, META)["plots"][0]["state"] == "ripe"


def test_partial_resync_rate_corrections_and_restart(monkeypatch):
    monkeypatch.setattr("apas.home_state.local_tables", lambda: (META, {}))
    f = empty()
    clock = Clock()
    model = HomeClock(clock)
    values = schema(True, True, compact=True).defaults
    model.observe(f, 1, values)
    for _ in range(6):
        clock.now += 5
        model.beat()
    new = deepcopy(f)
    new["economy"]["food"] -= 2
    new["server"] += 30
    model.request("food")
    assert model.due(values)
    assert model.observe(new, 1, values) == {"food"}
    state = model.report(values)
    assert state["ages"] == {"food": 0, "production": 30, "planting": 30}
    assert state["foodRate"] == 240 and state["next"] == 30
    assert state["planting"]["queue"] == 2
    model.request("planting")
    model.observe(new, 1, values)
    assert model.report(values)["corrections"] == {"planting": 1, "queue": 1}
    clock.now += 9
    assert model.report(values) is None and model.due(values)
    model.observe(new, 2, values)
    assert model.report(values)["corrections"] == {} and model.report(values)["foodRate"] is None
    new["economy"] = None
    model.observe(new, 2, values)
    assert model.report(values)["production"] is None and model.report(values)["food"] is None


def test_authenticated_calibration_only_queues_a_read(monkeypatch):
    d = LiveInstance("A", "test", "unused", "offline")
    hub = configure(ConsoleHub([d]))
    doc = hub.config(0)
    assert {p["name"] for p in doc["panels"]} == {"Home", "Plan", "HomeCheck", *HOME_TASKS}
    assert d.plan.store.values["HomeCheck.Scheduler.Enable"] is True
    with TestClient(create_app(hub, 25560, dist=None), base_url="http://127.0.0.1:25560",
                    headers={"x-console-client":"1"}) as client:
        token = client.get("/api/bootstrap").json()["session"]
        cmd = dict(action="calibrate_food", changes=[], revision=doc["revision"], confirmed=True)
        url = "/api/settings/0"
        assert client.post(url, json=cmd).status_code == 403
        client.headers["x-console-session"] = token
        assert client.post(url, json=cmd | {"action":"calibrate_other"}).status_code == 422
        assert client.post(url, json=cmd | {"revision":"expired"}).status_code == 409
        assert client.post(url, json=cmd | {"confirmed":False}).status_code == 422
        assert client.post(url, json=cmd | {"changes":[{"path":"Plan.Scheduler.Enable","value":True}]}).status_code == 409
        assert not d.tracker.pending
        assert client.post(url, json=cmd).status_code == 200
        assert d.tracker.pending == {"food"}
        assert hub.config(0) == doc and not d.plan.history


def test_forecast_never_exposes_executable_farm(monkeypatch):
    clock = Clock()
    d = LiveInstance("A", "test", "unused", "offline", clock=clock)
    hub = configure(ConsoleHub([d]))
    mock = Mock(return_value=dict(pid=11, generation=1, frame=20, monotonic_ms=1000,
                                  sampled_tid=2, farm=sample_farm(int(clock()))))
    monkeypatch.setattr(d, "read_sample", mock)
    d.poll()
    assert d.snapshot().status == "running"
    for _ in range(5):
        clock.now += 2
        assert d.predict_between_checks()
    current = d.snapshot()
    assert current.status == "idle" and "farm" not in current.payload
    assert hub.read(0)["view"]["payload"]["home_state"]["ages"]["planting"] == 10
    assert not d.plan.execute("AutoFarm").success
    mock.assert_called_once()
    clock.now += 9
    assert not d.snapshot().payload
    assert not d.predict_between_checks()


def test_migrate_legacy_schedule_preserves_pause_and_guard(tmp_path):
    device = LiveInstance("test", "test", "unused", "offline")
    hub = configure(ConsoleHub([device]), tmp_path)
    store = HomeSettings(schema(True, True), device.plan.store.path)
    store.save(store.revision, [{"path": "AutoFarm.Strategy.Batch", "value":"8"}])
    old = TaskPlan(store, {**TITLES, **HOME_TASKS}, lambda _: Result(True,"ok"),
                   path=device.plan.path)
    old.records["AutoFarm"]["inflight"] = True
    old.history.append(dict(name="HutReview", success=True, detail="ok", at="2026-01-01"))
    old.changed()
    configure(ConsoleHub([device]), tmp_path)
    assert device.plan.store.values["AutoFarm.Strategy.Batch"] == "8"
    assert device.plan.store.values["AutoFarm.Strategy.Mode"] == "manual"
    assert device.plan.history[0]["name"] == "HomeCheck"
    assert device.plan.records["AutoFarm"]["failures"] == 3 and not device.plan.enabled


@pytest.mark.skipif(not joint_assets.cache_present(), reason="local numerical tables required")
def test_local_planner_with_no_browser_bundles(tmp_path, monkeypatch):
    from apas.joint import solve_home
    assets = joint_assets.local_assets()
    import hashlib
    import json
    raw = json.dumps(assets["worker"], ensure_ascii=False, separators=(",", ":")).encode()
    assert hashlib.sha256(raw).hexdigest() == joint_assets.CATALOG
    (tmp_path / joint_assets.CATALOG).write_bytes(raw)
    for name, (_, digest) in joint_assets.FILES.items():
        if name != "worker":
            (tmp_path / digest).write_bytes((joint_assets.CACHE / digest).read_bytes())
    monkeypatch.setattr(joint_assets, "CACHE", tmp_path)
    monkeypatch.setattr(joint_assets, "urlopen", Mock(side_effect=AssertionError("network")))
    assert joint_assets.cache_present()
    assert solve_home(empty(), schema(True, True).defaults)["value"] > 0
    monkeypatch.setattr(joint_assets, "PLANNER", tmp_path / joint_assets.CATALOG)
    with pytest.raises(ConsoleError, match="求解器校验"):
        solve_home(empty(), schema(True, True).defaults)
