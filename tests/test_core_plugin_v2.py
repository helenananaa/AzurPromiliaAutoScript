"""SDK 2 acceptance with synthetic homes only. Never contact devices, markets or CDNs."""

import json
import socket
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sdk = pytest.importorskip("autoscript_host.sdk_v2")
from autoscript_core import AgentError, Journal, LocalAgent
from autoscript_core.agent.demo import Clock
from autoscript_core.agent.model import Policy
from autoscript_host.plugins import Registry
from autoscript_host.service import Host, Observer

from apas import core_plugin, joint, joint_assets
from apas.console import device_views
from apas.core_plugin_v2 import plugin
from apas.demo import sample_farm
from apas.observer import Snapshot, from_file, project
from apas.preferences import schema

HOURS = "HomeProduction.Joint.Hours"
BATCH = "AutoFarm.Strategy.Batch"
COLLECT = "AutoFarm.Strategy.Collect"
PRICE = "HomeProduction.Joint.Price"
SHOW = "Home.Fields.ShowEmpty"
HAS_CACHE = joint_assets.cache_present()


def edit(path, value):
    return {"path": path, "value": value}


def named(rows):
    return {item["id"]: item for item in rows}


def fields(doc):
    return {i["path"]: i for p in doc["panels"] for g in p["groups"] for i in g["items"]}


def packet(console):
    return sdk.workspace_payload(console, observe=console.observed is not None)


def demo(tmp_path):
    clock = Clock()
    node = LocalAgent(Journal(tmp_path / "node", "test"), Policy(slots=1), plugin.demo(clock), clock=clock)
    registry = Registry(tmp_path / "plugins", v2=("apas",))
    return Host(node, demo=True, registry=registry, plugins={"apas": plugin}, settings=tmp_path / "config")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    blocked = Mock(side_effect=AssertionError("unexpected I/O"))
    for obj, name in ((socket.socket, "connect"), (socket.socket, "connect_ex"), (socket, "getaddrinfo"),
                      (joint_assets, "urlopen"), (joint, "urlopen"), (joint_assets, "assets")):
        monkeypatch.setattr(obj, name, blocked)
    monkeypatch.setattr("apas.garden_actions.dispatch", blocked)
    monkeypatch.setattr("apas.observer.LiveInstance.read_sample", blocked)
    yield
    blocked.assert_not_called()


def test_config_roundtrip_and_projection_are_per_profile(tmp_path):
    host = demo(tmp_path)
    a, b = host.consoles.values()
    before, other = a.settings(), b.settings()
    form = fields(before)
    assert form.keys() == schema(False, True).defaults.keys()
    assert form[BATCH]["min"] == 1 and form[BATCH]["max"] == 12
    assert all(i["help"] and i["evidence"] for i in form.values())
    assert a.device_label != b.device_label
    assert a.control is b.control is None
    assert not packet(a)["actions"]
    assert len(named(packet(b)["pages"])["home"]["components"][0]["cells"]) == 12
    assert {p["category"] for p in before["panels"]} >= {"控制台", "家园", "状态检查"}

    host.save("A", before["revision"], [
        edit(BATCH, 12), edit(COLLECT, True), edit(SHOW, False), edit("Home.Inventory.Low", "5"),
        edit("Home.Inventory.Order", "few"), edit("HomeProduction.Materials.Orders", 6),
        edit("HomeProduction.Materials.Cost", 3), edit(HOURS, "12"),
    ])
    store = host.hubs["apas"].channels[0].settings
    assert store.values[BATCH] == "12" and store.values[COLLECT] is True
    saved = json.loads(store.path.read_text("utf8"))["values"]
    assert saved == store.values and saved[SHOW] is False
    assert before["revision"] != a.settings()["revision"] and b.settings() == other
    reopened = demo(tmp_path).consoles["A"]
    assert reopened.device_label == a.device_label
    assert fields(reopened.settings()) == fields(a.settings())
    view = packet(reopened)
    pages, cards = named(view["pages"]), named(view["resources"])
    assert cards["plots"]["value"] == 24 and cards["empty"]["value"] == 6
    assert cards["ripe"]["value"] == 4 and cards["thirsty"]["value"] == 3
    assert cards["seeds"]["value"] == 108 and cards["food"]["value"] == 3200
    home = named(pages["home"]["components"])
    cells = named(home["plots"]["cells"])
    assert len(cells) == 18 and "plot-1-6" not in cells
    assert "已成熟" in cells["plot-1-3"]["detail"]
    assert "需浇水" in cells["plot-1-8"]["detail"]
    assert named(home["hut"]["items"])["plant"]["value"] == "已驻守"
    inventory = named(pages["inventory"]["components"])
    assert inventory["seeds"]["rows"][0] == dict(item=310032, name="水灵瓜", grade=2, count=3, low=True)
    assert inventory["materials"]["rows"][0] == dict(item=400101, count=32)
    assert "需求 18" in named(pages["planner"]["components"][0]["items"])["prepare"]["value"]


def test_native_and_sdk_validation_atomicity(tmp_path, monkeypatch):
    host = demo(tmp_path)
    a, b = host.consoles.values()
    initial = a.settings()
    rev = initial["revision"]
    solve = Mock(side_effect=AssertionError("invalid draft reached solver"))
    monkeypatch.setattr(joint, "solve_home", solve)
    for callback in (a.save, a.preview):
        for changes in (
            [edit(BATCH, 0)], [edit(BATCH, 13)], [edit(BATCH, "3")], [edit(BATCH, True)],
            [edit(COLLECT, 1)], [edit(HOURS, 12)], [edit(HOURS, "3")], [edit("Other", 1)],
            [edit(COLLECT, True), edit(COLLECT, False)], [edit(SHOW, False), edit(BATCH, -1)],
            [edit(BATCH, 2)] * 33, [dict(edit(BATCH, 2), extra=True)], None, {},
        ):
            with pytest.raises(AgentError):
                callback(rev, changes)
        with pytest.raises(AgentError):
            callback(b.settings()["revision"], [edit(BATCH, 3)])
    with pytest.raises(AgentError):
        a.save(rev, [])
    assert a.settings() == initial and not (tmp_path / "config").exists()
    a.save(rev, [edit(BATCH, 3)])
    with pytest.raises(AgentError):
        a.preview(rev, [])
    with pytest.raises(AgentError):
        a.save(rev, [edit(BATCH, 2)])
    # A writer with its own in-memory revision must also pass the native file lease check.
    writer = demo(tmp_path).consoles["A"]
    writer.save(writer.settings()["revision"], [edit(BATCH, 4)])
    with pytest.raises(AgentError, match="其他服务"):
        a.save(a.settings()["revision"], [edit(BATCH, 5)])
    assert fields(demo(tmp_path).consoles["A"].settings())[BATCH]["value"] == 4
    solve.assert_not_called()


def test_only_explicit_preview_solves_and_rechecks_revision(tmp_path, monkeypatch):
    host = demo(tmp_path)
    a = host.consoles["A"]
    channel = host.hubs["apas"].channels[0]
    solve = Mock(side_effect=AssertionError("background solve"))
    monkeypatch.setattr(joint, "solve_home", solve)
    a.save(a.settings()["revision"], [edit("AutoFarm.Strategy.Mode", "joint"),
                                      edit("HomeProduction.Materials.Mode", "joint")])
    for _ in range(3):
        packet(a)
        a.read()
        a.settings()
    for name in ("HomeProduction", "AutoFarm"):
        assert "显式试算" in channel.plan.execute(name).detail
    solve.assert_not_called()
    revision = a.settings()["revision"]

    def during_solve(farm, values, *, offline):
        assert offline and values[BATCH] == "4" and values[COLLECT] is True
        assert values[HOURS] == "24" and values[SHOW] is True
        # A concurrent save can take the hub lock while preview computes.
        with ThreadPoolExecutor(1) as pool:
            pool.submit(a.save, revision, [edit(SHOW, False)]).result(timeout=3)
        raise OSError("private file name")

    monkeypatch.setattr(joint, "solve_home", during_solve)
    with pytest.raises(AgentError, match="试算期间"):
        a.preview(revision, [edit(HOURS, "24"), edit(BATCH, 4), edit(COLLECT, True)])
    assert fields(a.settings())[BATCH]["value"] == 1


def test_missing_or_corrupt_assets_and_market_never_download(tmp_path, monkeypatch):
    a = demo(tmp_path).consoles["A"]
    cache = tmp_path / "private"
    monkeypatch.setattr(joint_assets, "CACHE", cache)
    before = a.settings()
    rev = before["revision"]
    assert named(packet(a)["pages"])["planner"]["status"] == "unavailable"
    page = sdk.preview_payload(a, rev, [], demo=True)
    assert page["id"] == "planner" and page["status"] == "unavailable" and "本地" in page["hint"]
    assert not cache.exists()
    cache.mkdir()
    broken = cache / joint_assets.FILES["worker"][1]
    broken.write_bytes(b"private")
    assert "校验失败" in a.preview(rev, []).hint
    assert broken.read_bytes() == b"private"
    assert "行情" in a.preview(rev, [edit(PRICE, "market")]).hint
    monkeypatch.setattr(joint, "solve_home", Mock(side_effect=OSError(str(broken))))
    page = a.preview(rev, [])
    assert page.status == "unavailable" and "private" not in page.hint
    assert a.settings() == before


def test_observe_does_not_inherit_or_attach_device_authority(tmp_path):
    devices = device_views(["甲=private-one", "乙=private-two"], "unused")
    for device in devices:
        device.driver = SimpleNamespace(farm_actions=True)
    a, b = devices
    clock = Clock()
    a._clock = clock
    a._started = clock()
    farm = project(sample_farm(int(clock())))
    farm["economy"] = None
    farm["workers"][0] = None
    farm["stock"] = []
    a._view = Snapshot("running", "家园已核验", {"farm": farm, "serial": "private-one"})
    host = Observer(Registry(tmp_path / "plugins", v2=("apas",)), {"apas": plugin})
    host.attach("apas", ["a", "b"], devices, tmp_path)
    first, second = host.consoles.values()
    assert first.save is first.control is a.plan is None
    assert not first.settings()["writable"] and first.observed()[0] == "running"
    assert "Home.Observer.Interval" in fields(first.settings())
    assert not host.hubs["apas"].channels[0].plan.guarded
    assert first.device_label != second.device_label
    assert plugin.bind(None, ["b", "a"], [b, a], False, None).instances["a"].device_label == first.device_label
    view = packet(first)
    assert "private" not in json.dumps([view, first.read(), first.settings(), host.public()])
    cards = named(view["resources"])
    assert cards["seeds"]["value"] == 0 and cards["seeds"]["status"] == "ok"
    assert cards["food"]["value"] is None and cards["food"]["status"] == "unavailable"
    assert named(view["pages"])["home"]["status"] == "ok"
    rev = first.settings()["revision"]
    assert "生产观测" in host.preview("a", rev, [edit(HOURS, "2")])["hint"]
    with pytest.raises(AgentError):
        host.save("a", rev, [edit(SHOW, False)])
    clock.now += a.ttl
    assert "过期" in named(packet(first)["pages"])["home"]["hint"]
    for console in (first, second):
        pages = named(packet(console)["pages"])
        assert pages["device"]["status"] == "ok"
        assert all(pages[p]["status"] == "unavailable" for p in ("home", "inventory", "planner"))
    assert not list(tmp_path.iterdir())


def test_stale_or_oversized_data_cannot_be_planned(monkeypatch):
    device, = device_views(["synthetic"], "unused")
    farm = project(sample_farm(1800000000))
    device._view = Snapshot("unknown", "等待核验", {"farm": farm})
    console = plugin.bind(None, ["a"], [device], False, None).instances["a"]
    solve = Mock(side_effect=AssertionError("unsafe snapshot reached solver"))
    monkeypatch.setattr(joint, "solve_home", solve)
    rev = console.settings()["revision"]
    stale = packet(console)
    assert named(stale["pages"])["inventory"]["status"] == "stale"
    assert named(stale["resources"])["plots"]["status"] == "stale"
    assert "过期" in console.preview(rev, []).hint
    for bad in (dict(stock=farm["stock"] * 400), dict(plots=farm["plots"] * 50), dict(exp=2**53)):
        device.snapshot = lambda bad=bad: Snapshot("running", "家园已核验", {"farm": farm | bad})
        assert named(packet(console)["pages"])["home"]["status"] == "unavailable"
        assert console.read()["metrics"] == []
        assert console.preview(rev, []).status == "unavailable"
    solve.assert_not_called()


def test_repeated_stacks_unknown_fields_and_no_false_maturity(tmp_path):
    host = demo(tmp_path)
    a = host.consoles["A"]
    farm = host.node.drivers["A"].instance.snapshot().payload["farm"]
    farm["stock"].append(dict(farm["stock"][-1], quantity=3))
    farm["stock"][0]["name"] = "private-path"
    farm["plots"][0]["crop"].update(remaining=0, needs_water=None)
    farm["workers"][1] = None
    a.save(a.settings()["revision"], [edit("Home.Inventory.Low", "5")])
    view = packet(a)
    assert "private" not in json.dumps(view)
    assert named(view["resources"])["thirsty"]["status"] == "unavailable"
    pages = named(view["pages"])
    assert not any(r["low"] for r in pages["inventory"]["components"][0]["rows"])
    home = named(pages["home"]["components"])
    assert "等待成熟核验" in home["plots"]["cells"][0]["detail"]
    assert named(home["hut"]["items"])["water"]["status"] == "unavailable"


def test_managed_profile_keeps_native_lifecycle_without_live_actions(tmp_path):
    device, = device_views(["private-device"], "unused")
    device.driver = SimpleNamespace(farm_actions=True)
    device.snapshot = lambda: Snapshot("running", "家园已核验", {"farm": project(sample_farm(1800000000))})
    assert plugin.factory is core_plugin.plugin.factory and plugin.validate is core_plugin.plugin.validate
    assert plugin.observe is core_plugin.plugin.observe and plugin.terminal is None
    node = demo(tmp_path).node
    device.key = "A"
    other = node.drivers["B"].instance
    node.drivers["A"].instance = device
    other = replace(other, source="file")
    group = plugin.bind(node, ["A", "B"], [other, device], False, tmp_path)
    a = group.instances["A"]
    assert a.control is group.native_server is None and not packet(a)["actions"]
    assert not device.plan.guarded and "预演" in device.plan.execute("AutoFarm").detail
    a.save(a.settings()["revision"], [edit("Home.Observer.Interval", "5"), edit(COLLECT, True)])
    assert device.interval() == 5 and "预演" in device.plan.execute("AutoFarm").detail
    node.profiles["A"] = replace(node.profiles["A"], account="new")
    new = plugin.bind(node, ["A", "B"], [device, other], False, tmp_path).instances["A"]
    assert new.device_label == a.device_label and fields(new.settings())[COLLECT]["value"] is False
    device.goal = "foreground"
    fg = plugin.bind(node, ["A", "B"], [device, other], False, None).instances["A"]
    assert fg.preview is fg.settings is fg.save is None
    assert not packet(fg)["preview"] and named(packet(fg)["pages"])["home"]["status"] == "unavailable"


@pytest.mark.skipif(not HAS_CACHE, reason="requires five locally pinned Archive resources")
def test_real_offline_joint_draft_is_side_effect_free(tmp_path):
    host = demo(tmp_path)
    a = host.consoles["A"]
    channel = host.hubs["apas"].channels[0]
    with host.node.open():
        host.node.tick()
        settings = a.settings()
        before = deepcopy((host.node.status(), channel.plan.status(), channel.instance.snapshot(), packet(a)))
        files = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p.suffix != ".lock"}
        for hours in ("8", "12"):
            changes = [] if hours == "8" else [
                edit(HOURS, hours), edit(BATCH, 3), edit(COLLECT, True),
                edit("HomeProduction.Materials.Orders", 17),
            ]
            page = host.preview("A", settings["revision"], changes)
            assert page["id"] == "planner" and page["status"] == "ok"
            parts = named(page["components"])
            result = named(parts["forecast"]["items"])
            assert result["hours"]["value"] == int(hours) and result["value"]["value"] > 0
            assert parts["sales"]["rows"] and parts["recipes"]["rows"]
            assert "领取" in result["next"]["value"]
            if changes:
                assert "需求 17" in named(parts["manual"]["items"])["prepare"]["value"]
            assert a.settings() == settings
            assert before == (host.node.status(), channel.plan.status(), channel.instance.snapshot(), packet(a))
            assert files == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p.suffix != ".lock"}


@pytest.mark.skipif(not HAS_CACHE, reason="requires five locally pinned Archive resources")
def test_real_offline_file_plan_known_yield_and_seed_budget(tmp_path):
    raw = sample_farm(1800000000)
    raw["buildings"][-1].update(queue=[], pending=[])
    for plot in raw["buildings"][:-1]:
        plot.update(crop={"seedId": 0, "effective": 0}, worker=0)
    path = tmp_path / "private.json"
    path.write_text(json.dumps(raw), encoding="utf8")
    console = plugin.bind(None, ["file"], [from_file(path)], False, None).instances["file"]
    doc = console.settings()
    assert console.save is None and not doc["writable"]
    page = sdk.preview_payload(console, doc["revision"], [edit("HomeProduction.SeedBudget.Batch", 3)],
                               observe=True)
    assert page["status"] == "ok"
    parts = named(page["components"])
    facts = named(parts["forecast"]["items"])
    assert facts["value"]["value"] == 13875 and facts["next"]["value"] == "普通金麦种子 × 3"
    assert any(s["name"] == "普通金麦种子" and s["count"] >= 3 for s in parts["seeds"]["rows"])
    assert console.settings() == doc


def test_v1_still_mounts_its_native_console(tmp_path):
    v1 = core_plugin.plugin
    assert v1.version_api == 1 and callable(v1.terminal)
    node = demo(tmp_path).node
    group = v1.bind(node, ["A", "B"], None, True, None)
    assert group.native_server and group.instances["A"].read()["tiles"]["rows"]
    assert not hasattr(group.instances["A"], "workspace")
