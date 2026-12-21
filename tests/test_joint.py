"""Offline joint task boundaries. No device access and no downloads in the test suite."""
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from apas import joint
from apas import joint_assets
from apas.demo import sample_farm
from apas.garden import Strategy
from apas.joint_assets import CACHE, FILES
from apas.observer import from_file, project
from apas.preferences import HomeSettings, configure, execute_task, schema
from autoscript.files import ConsoleError
from autoscript.hub import ConsoleHub, Snapshot
from autoscript.scheduler import MASTER, Result
from autoscript.server import create_app


def fixture():
    raw = sample_farm(1800000000)
    raw["buildings"][-1].update(pending=[], queue=[])
    for b in raw["buildings"][:-1]:
        b.update(crop={"seedId": 0, "effective": 0}, worker=0)
    store = HomeSettings(schema(True, True, True))
    store.values.update({MASTER: True, "AutoFarm.Scheduler.Enable": True,
                         "AutoFarm.Strategy.Mode": "joint", "AutoFarm.Strategy.Batch": "3"})
    return raw, store


def test_preview_on_file_validates_without_persisting(tmp_path, monkeypatch):
    raw, _ = fixture()
    path = tmp_path / "farm.json"
    path.write_text(json.dumps(raw), encoding="utf8")
    hub = configure(ConsoleHub([from_file(path)]))
    solve = Mock(return_value={"value": 12})
    monkeypatch.setattr(joint, "solve_home", solve)
    with TestClient(create_app(hub, 25560, dist=None), base_url="http://127.0.0.1:25560",
                    headers={"x-console-client":"1"}) as client:
        url = "/api/settings/0"
        settings = client.get(url).json()
        patch = {"path":"HomeProduction.Joint.Hours", "value":"12"}
        cmd = {"action":"preview", "confirmed":True, "revision":settings["revision"], "changes":[patch]}
        assert client.post(url, json=cmd).status_code == 403
        client.headers["x-console-session"] = client.get("/api/bootstrap").json()["session"]
        assert client.post(url, json=cmd | {"revision":"old"}).status_code == 409
        assert client.post(url, json=cmd | {"changes":[patch | {"value":"777"}]}).status_code == 409
        solve.assert_not_called()
        assert client.post(url, json=cmd).json() == {"value":12}
        assert solve.call_args.args[1][patch["path"]] == "12"
        assert client.get(url).json() == settings
        assert hub.channels[0].plan is None


def test_no_auto_dispatch_without_separate_permission(monkeypatch):
    raw, store = fixture()
    source = SimpleNamespace(snapshot=lambda: Snapshot("running", "", {"farm":project(raw)}))
    result = {"hours":8,"value":123,"reason":"试算","pick":{"item":310006,"count":2},"sales":[]}
    monkeypatch.setattr(joint,"solve_home",lambda *a:result)
    dispatch = Mock(return_value=Result(True, "ok"))
    monkeypatch.setattr("apas.garden_actions.dispatch",dispatch)
    assert "预演" in execute_task("AutoFarm",source,store,True).detail
    store.values["AutoFarm.JointFarm.Follow"] = True
    store.values["HomeProduction.Materials.Mode"] = "joint"
    assert "仅试算" in execute_task("HomeProduction",source,store,True).detail
    assert "预演" in execute_task("AutoFarm",source,store,False).detail
    dispatch.assert_not_called()
    assert execute_task("AutoFarm",source,store,True).success
    assert dispatch.call_args.args[1] == Strategy("manual",310006,2,5,False)
    assert dispatch.call_args.kwargs["joint"][0] is store.values


def test_changed_inputs_and_failures_never_fall_back(monkeypatch):
    raw, store = fixture()
    source = SimpleNamespace(snapshot=lambda: Snapshot("running","",{"farm":project(raw)}))
    store.values["AutoFarm.JointFarm.Follow"] = True
    dispatch = Mock()
    monkeypatch.setattr("apas.garden_actions.dispatch",dispatch)
    def changed(*args):
        store.values = store.values | {"AutoFarm.Strategy.Batch":"1"}
        return {}
    monkeypatch.setattr(joint,"solve_home",changed)
    assert "重算" in execute_task("AutoFarm",source,store,True).detail
    monkeypatch.setattr(joint,"solve_home",Mock(side_effect=ConsoleError("缺少设施")))
    assert not execute_task("AutoFarm",source,store,True).success
    dispatch.assert_not_called()


def test_missing_economy_and_bad_counts_fail_closed():
    raw, store = fixture()
    raw["economy"]["stock"].append([400101, -1])
    assert project(raw)["economy"] is None
    with pytest.raises(ConsoleError,match="生产观测"):
        joint.solve_home(project(raw),store.values)


def test_planner_retains_specific_rejection_messages(monkeypatch):
    wrong_day = b'{"status":"current","snapshot":{"date":"2026-12-21"}}'
    monkeypatch.setattr(joint, "urlopen", lambda *a, **kw: BytesIO(wrong_day))
    with pytest.raises(ConsoleError, match="行情日期"):
        joint.quotes("2026-12-22")
    monkeypatch.setattr(joint_assets, "assets", lambda: {"worker": "", "simplex": ""})
    monkeypatch.setattr(joint_assets.subprocess, "run",
                        lambda *a, **kw: SimpleNamespace(stdout=b'{"feasible":false}'))
    with pytest.raises(ConsoleError, match="可行方案"):
        joint_assets.solve({})


@pytest.mark.skipif(not all((CACHE / digest).is_file() for _,digest in FILES.values()),
                    reason="prefetch pinned Worker with python -m apas.joint_assets")
def test_real_worker(monkeypatch):
    monkeypatch.setattr("apas.joint_assets.urlopen",Mock(side_effect=AssertionError("unexpected network")))
    raw, store = fixture()
    farm = project(raw)
    calc = lambda: joint.solve_home(farm,store.values)
    result = calc()
    assert result["pick"] == {"item":310001, "name":"普通金麦种子", "count":3}
    assert {r["name"] for r in result["sales"]} >= {"普通金麦腿扒千层","普通暖洋洋炖菜","旋转小马音乐盒"}
    assert result["value"] == 13875
    store.values.update({"HomeProduction.Joint.Staff":"50","HomeProduction.Joint.Limit":"2"})
    result = calc()
    assert sum(x["count"] for x in result["sales"]) <= 2.01
    assert any("比较 9 种排班" in note for note in result["notes"])
    store.values["HomeProduction.Joint.Food"] = "4000"
    store.values["AutoFarm.Strategy.Reserve"] = "46"
    assert calc()["pick"]["count"] == 2
    farm["pending"] = [{"item":400101,"quantity":100}]
    assert calc()["pick"] is None
    farm["pending"] = []
    farm["workers"][0] = 0
    assert calc()["pick"] is None
