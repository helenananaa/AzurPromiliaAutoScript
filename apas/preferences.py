"""Shared profile settings. Only a local null-render host can authorize farm input."""

from dataclasses import replace
from pathlib import Path

from autoscript.agent.state import fingerprint
from autoscript.scheduler import TaskPlan, Result
from autoscript.settings import Field, Schema, SettingsStore

from .tasks import TITLES, inspect_home, panels
from .garden import HOME_TASKS, GROUPS, Strategy, decide, materials


def schema(device: bool, scheduled=False, live=False):
    groups = {
        "Fields": (
            "农田",
            {
                "ShowEmpty": Field("显示无种子地块", "隐藏空地后仍保留田地总数。", True),
            },
        ),
        "Inventory": (
            "种子库存",
            {
                "Order": Field(
                    "库存排序",
                    "调整 Web 和终端库存列表的顺序。",
                    "original",
                    (("original", "背包顺序"), ("few", "数量从少到多"), ("many", "数量从多到少")),
                ),
                "Low": Field(
                    "低库存提示",
                    "同一物品号合计不超过阈值时标记，不会购买种子。",
                    "0",
                    (("0", "关闭"), ("5", "5 颗"), ("10", "10 颗"), ("20", "20 颗")),
                ),
            },
        ),
    }
    if device:
        groups["Observer"] = (
            "设备观测",
            {
                "Interval": Field(
                    "采样间隔",
                    "本次读取结束到下次开始的间隔。快照核验规则保持不变。",
                    "2",
                    (("2", "2 秒"), ("3", "3 秒"), ("5", "5 秒")),
                ),
            },
        )
    return Schema({"Home": ("家园观测", groups), **(panels(device, live) if scheduled else {})})


class HomeSettings(SettingsStore):
    def describe(self):
        doc = super().describe()
        for panel in doc["panels"]:
            panel["category"] = GROUPS.get(panel["name"], "控制台")
        return doc

    def save(self, revision, changes):
        result = super().save(revision, changes)
        if any(c["path"].split(".")[0] in HOME_TASKS for c in changes):
            result["message"] = "家园任务已保存"
        return result

    def display(self, payload):
        farm = payload.get("farm")
        if not farm:
            return payload
        order = self.values["Home.Inventory.Order"]
        low = int(self.values["Home.Inventory.Low"])
        totals = {}
        for s in farm["stock"]:
            totals[s["item"]] = totals.get(s["item"], 0) + s["quantity"]
        stock = [{**s, "low": 0 < low and totals[s["item"]] <= low} for s in farm["stock"]]
        if order != "original":
            stock.sort(key=lambda s: s["quantity"], reverse=order == "many")
        return {
            **payload,
            "farm": {**farm, "stock": stock, "show_empty": self.values["Home.Fields.ShowEmpty"]},
        }


def execute_task(name, source, store, live):
    if name not in HOME_TASKS:
        return inspect_home(name, source.snapshot())
    values = store.values
    farm = source.snapshot().payload.get("farm")
    if not farm:
        return Result(False, "未取得家园快照")
    if name == "HomeProduction":
        return Result(True, materials(farm, values))
    rule = Strategy.read(values)
    if not live or rule.mode != "manual":
        return Result(True, "预演 · " + decide(farm, rule).detail)
    from .garden_actions import dispatch
    return dispatch(source, rule, store)


def configure(hub, directory: Path | None = None):
    for channel in hub.channels:
        inst = channel.instance
        if inst.game != "apas":
            continue
        if getattr(inst, "goal", "home") != "home":
            continue
        device = inst.source == "device"
        identity = inst.device_binding if device else inst.key
        filename = fingerprint([inst.game, inst.source, identity]) + ".json"
        scheduled = device or (hub.node is not None and hub.mode == "demo")
        live = bool(device and getattr(getattr(inst, "driver", None), "farm_actions", False))
        if live:
            hub.mode = "automation"
        store = HomeSettings(
            schema(device, scheduled, live), directory.resolve() / filename if directory else None
        )
        channel.settings = store
        if scheduled:
            journal = store.path.with_suffix(".apas.tasks") if store.path and device else None
            # Demo and offline data never carry over task evidence to real devices.
            kwargs = {"clock": hub.node.clock} if hub.node else {}
            channel.plan = TaskPlan(
                store,
                {**TITLES, **HOME_TASKS},
                lambda name, source=inst, settings=store, real=live: execute_task(name, source, settings, real),
                groups=GROUPS, previous=TITLES, guarded=("AutoFarm",) if live else (),
                path=journal,
                **kwargs,
            )
            if device:
                inst.plan = channel.plan
            else:
                hub.node.drivers[inst.key].plan = channel.plan
                if channel.plan.status()["next_run"] is None:
                    # A previously paused demo profile must not reserve a slot on startup.
                    hub.node.profiles[inst.key] = replace(hub.node.profiles[inst.key], enabled=False)
        if device:
            inst.interval = lambda settings=store: int(settings.values["Home.Observer.Interval"])
    return hub
