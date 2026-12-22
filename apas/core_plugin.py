"""APAS plugin. Only the existing managed slot can acquire a MuMu instance."""

from autoscript import server
from autoscript.hub import ConsoleHub, Snapshot

from autoscript_core import AgentError
from autoscript_core.agent.demo import ExampleGame
from autoscript_core.agent.model import Observation, Profile, require
from autoscript_host.sdk import Console, GamePlugin, Group

from .console import device_views
from .demo import sample_farm
from .observer import StaticInstance, from_file, project
from .preferences import configure
from .shared import factory_for


class ScheduledDemo(ExampleGame):
    """Only tick an APAS plan while holding this account's simulated slot."""

    plan = None

    def revision(self):
        return self.plan.revision if self.plan else super().revision()

    def observe(self, token):
        if not self.plan:
            return super().observe(token)
        if token != self.token:
            return Observation("unknown")
        if self.release_at is not None:
            if self.clock() < self.release_at:
                return Observation("draining")
            self.token = None
            state = self.plan.status()
            if state["next_run"] is None:
                return Observation("stopped")
            return Observation("released", state["next_run"], state["revision"])
        self.plan.tick()
        state = self.plan.status()
        if state["next_run"] is None:
            self.token = None
            return Observation("stopped")
        if state["phase"] == "waiting":
            return Observation("idle", state["next_run"], state["revision"])
        return Observation("busy", detail="执行模拟家园巡检")

    def request_yield(self, token, reason):
        if self.plan:
            # All synthetic inspections finish within observe(). No in-flight action remains.
            self.busy_until = self.clock()
        super().request_yield(token, reason)


def demo(clock):
    pairs = []
    for i, (key, account, name) in enumerate(
        [("A", "first", "星原 · 一号"), ("B", "second", "星原 · 二号")]
    ):
        driver = ScheduledDemo(f"mumu{i + 1}", clock, duration=12, period=60)
        driver.instance = StaticInstance(
            name,
            Snapshot("idle", "模拟家园快照", {"farm": project(sample_farm(int(clock()), i))}),
            key=key,
            source="demo",
        )
        pairs.append((Profile(key, "apas", account, "queued", enabled=True), driver))
    return pairs


def observe(args, stack):
    try:
        if args.file:
            return [from_file(args.file)]
        views = device_views(args.serial or [], args.adb)
        for view in views:
            stack.enter_context(view)
        return views
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError, OverflowError):
        raise AgentError("请核对 APAS 设备或离线快照") from None


def native_changes(changes):
    # Native APAS stores checked, canonical decimal strings. bool subclasses int.
    return [
        {"path": c["path"], "value": str(c["value"]) if type(c["value"]) is int else c["value"]}
        for c in changes
    ]


def console(hub, index, *, readonly=False, legacy_sections=True):
    channel = hub.channels[index]

    def read():
        view = hub.read(index)["view"]
        schedule = view["schedule"] or {}
        titles = {row["name"]: row["title"] for row in schedule.get("tasks", [])}
        history = [
            f"{r['at']} · {titles.get(r['name'], r['name'])} · {r['detail']}"
            for r in schedule.get("history", [])
        ]
        data = {
            "note": schedule.get("warning") or view["currentTask"],
            "tasks": schedule.get("tasks", []),
            "history": history,
            "logs": view["logs"]["entries"],
        }
        farm = view["payload"].get("farm")
        if farm:
            plots, stock = farm["plots"], farm["stock"]
            crops = [r["crop"] for r in plots if r["crop"]]
            ripe = sum(c["state"] == 4 for c in crops)
            data["metrics"] = [
                ["田地总数", len(plots)],
                ["生长中", len(crops) - ripe],
                ["已成熟", ripe],
                ["背包种子", sum(s["quantity"] for s in stock)],
            ]
            if not legacy_sections:
                return data
            tiles = []
            for plot in plots:
                crop = plot["crop"]
                if not crop and not farm["show_empty"]:
                    continue
                state = (
                    ("已成熟" if crop["state"] == 4 else "需浇水" if crop["needs_water"] else "生长中")
                    if crop
                    else "空地"
                )
                tiles.append(
                    [
                        str(plot["grid"]),
                        crop["name"] if crop else "未种植",
                        state,
                        "warn" if state in {"已成熟", "需浇水"} else "ok" if crop else "",
                    ]
                )
            data["tiles"] = {"title": "农田分布", "rows": tiles}
            data["sections"] = [
                {
                    "title": "种子库存",
                    "rows": [
                        f"{s['name']} · {s['grade']} 星 × {s['quantity']}"
                        + (" · 低库存" if s["low"] else "")
                        for s in stock
                    ],
                },
                {
                    "title": "耕作小屋",
                    "rows": [
                        f"{key} · {'已驻守' if flag else '空闲'}"
                        for key, flag in zip(("播种", "浇水", "收割"), farm["workers"], strict=True)
                    ],
                },
            ]
        return data

    def current():
        if not channel.plan:
            return ""
        return channel.plan.titles.get(channel.plan.status()["current"], "")

    def observed():
        snapshot = channel.instance.snapshot()
        return snapshot.status, snapshot.detail

    def describe():
        doc = hub.config(index)
        for panel in doc["panels"]:
            for group in panel["groups"]:
                for item in group["items"]:
                    if item["type"] == "integer":
                        item["min"], item["max"] = item["bounds"]
                        item["value"] = int(item["value"])
        return doc

    def save(revision, changes):
        return hub.config(index, {"revision": revision, "changes": native_changes(changes)})["message"]

    return Console(
        channel.instance.label,
        read,
        describe if channel.settings else None,
        save if channel.settings and not readonly else None,
        current,
        observed,
    )


def make_hub(node, keys, views, demo, settings, *, explicit_preview=False):
    views = views or [node.drivers[k].instance for k in keys]
    bindings = None
    if node is not None:
        by_key = {view.key: view for view in views}
        bindings = {k: p.account for k, p in node.profiles.items() if p.game == "apas"}
        require(len(views) == len(keys) and set(by_key) == set(keys) == set(bindings),
                "APAS 实例与宿主不匹配")
        views = [by_key[k] for k in keys]
    hub = ConsoleHub(views, demo=demo, shared=True)
    configure(hub, settings, explicit_preview=explicit_preview,
              observing=explicit_preview and node is None, bindings=bindings,
              clock=node.clock if node is not None else None)
    if demo and node is not None:
        for channel in hub.channels:
            node.drivers[channel.instance.key].plan = channel.plan
    return hub


def bind(node, keys, views, demo, settings):
    hub = make_hub(node, keys, views, demo, settings)
    return Group({k: console(hub, i) for i, k in enumerate(keys)}, hub, server)


def factory(args):
    create = factory_for(
        set(args.manage_mumu),
        manager=args.manager,
        adb=args.adb,
        settings_dir=args.settings_dir,
        null_render=args.null_render,
        timeout=args.timeout,
    )
    return lambda profile, options: create(profile, options, None)


def validate(args, profiles):
    require(
        {f"mumu-{n}" for n in args.manage_mumu} == {p.id for p in profiles},
        "授权编号与节点内的 MuMu 不匹配",
    )


def terminal(port, row, control):
    from autoscript.client import Client

    from .tui.app import ConsoleTUI

    client = Client(port, shared=True).connect()
    i = row["index"]
    require(0 <= i < len(client.labels) and client.labels[i] == row["name"], "APAS 实例已切换")
    return ConsoleTUI(client, i)


plugin = GamePlugin("apas", bind, demo, factory, observe, validate, terminal)
