"""Presentation and sampling only. No game commands are configurable."""

from dataclasses import replace
from pathlib import Path

from autoscript.agent.state import fingerprint
from autoscript.scheduler import TaskPlan
from autoscript.settings import Field, Schema, SettingsStore

from .tasks import TITLES, inspect_home, panels


def schema(device: bool, scheduled=False):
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
    return Schema({"Home": ("家园观测", groups), **(panels(device) if scheduled else {})})


class HomeSettings(SettingsStore):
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
        store = HomeSettings(
            schema(device, scheduled), directory.resolve() / filename if directory else None
        )
        channel.settings = store
        if scheduled:
            journal = store.path.with_suffix(".apas.tasks") if store.path and device else None
            # Demo and offline data never carry over task evidence to real devices.
            kwargs = {"clock": hub.node.clock} if hub.node else {}
            channel.plan = TaskPlan(
                store,
                TITLES,
                lambda name, source=inst: inspect_home(name, source.snapshot()),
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
