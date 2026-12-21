"""Shared profile settings. Only a local null-render host can authorize farm input."""

from dataclasses import replace
from pathlib import Path

from autoscript.agent.state import fingerprint
from autoscript.files import ConsoleError
from autoscript.scheduler import TaskPlan, Result
from autoscript.settings import Field, Schema, SettingsStore

from .tasks import TITLES, inspect_home, panels
from .garden import HOME_TASKS, GROUPS, Strategy, decide, materials


def schema(device: bool, scheduled=False, live=False, offline=False, *, compact=False):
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
    tasks = panels(device, live) if scheduled else {}
    if scheduled and compact:
        calibration = tasks["HomeCheck"][1]
        tasks["HomeCheck"] = ("状态校准", calibration)
        scheduler = calibration["Scheduler"][1]
        scheduler["Enable"] = Field("自动校准", "按事件和最长间隔校准，关闭后仍可手动校准。", True)
        scheduler["SuccessInterval"] = replace(
            scheduler["SuccessInterval"], title="最长校准间隔", default="60",
            help="成熟、队列变化或执行任务时可提前校准。")
        calibration["Scope"] = ("自动校准范围", {
            "planting": Field("种植与小屋", "核对地块、种子队列和农务工位。", True),
            "production": Field("手工与加工", "核对加工设施、队列数量和派驻情况。", True),
            "food": Field("餐桌与消耗", "核对餐桌余量，使用连续读数估算消耗。", True),
        })
        for task, group in (("AutoFarm", "Strategy"), ("HomeProduction", "Materials")):
            fields = tasks[task][1][group][1]
            fields["Mode"] = replace(fields["Mode"], default="joint")
    if offline:
        forms = panels(False)
        production = forms["HomeProduction"][1]
        seed = forms["AutoFarm"][1]["Strategy"][1]
        tasks["HomeProduction"] = ("联合规划", {
            "SeedBudget": ("离线种植预算", {k: seed[k] for k in ("Batch", "Reserve")}),
            "Joint": production["Joint"],
        })
    return Schema({"Home": ("家园观测", groups), **tasks})


class HomeSettings(SettingsStore):
    explicit_preview = False
    tracker = None

    @staticmethod
    def preview(snapshot, values, *, offline=False):
        from .joint import solve_home
        if "HomeProduction.SeedBudget.Batch" in values:
            values = schema(False, True).defaults | values
            for key in ("Batch", "Reserve"):
                values["AutoFarm.Strategy."+key] = values["HomeProduction.SeedBudget."+key]
        farm = snapshot.payload.get("farm")
        if offline:
            return solve_home(farm, values, offline=True)
        if not farm and snapshot.payload.get("last_farm"):
            result = solve_home(snapshot.payload["last_farm"], values)
            result["notes"].insert(0, "使用上次家园实测库存。推算中的收获和返种不计入背包。")
            return result
        return solve_home(farm, values)

    def describe(self):
        doc = super().describe()
        if "HomeCheck.Scope.planting" in self.values:
            # Retain the old paths only for reading existing preferences.
            doc["panels"] = [p for p in doc["panels"] if p["name"] not in ("CropReview", "HutReview")]
        for panel in doc["panels"]:
            panel["category"] = GROUPS.get(panel["name"], "控制台")
        return doc

    def save(self, revision, changes):
        if "HomeCheck.Scope.planting" in self.values:
            self.schema.document(self.values).apply(changes)
            if any(c["path"].startswith(("CropReview.", "HutReview.")) for c in changes):
                raise ConsoleError("旧检查项已合并至状态校准")
            updated = self.values | {c["path"]: c["value"] for c in changes}
            if updated["HomeCheck.Scheduler.Enable"] and not any(
                enabled for path, enabled in updated.items() if path.startswith("HomeCheck.Scope.")
            ):
                raise ConsoleError("请至少保留一项校准范围，或关闭自动校准")
        result = super().save(revision, changes)
        if self.tracker and self.values["HomeCheck.Scheduler.Enable"] and any(
            c["path"].startswith("HomeCheck.") for c in changes
        ):
            for path, enabled in self.values.items():
                if path.startswith("HomeCheck.Scope.") and enabled:
                    self.tracker.request(path.split(".")[-1])
        if any(c["path"].split(".")[0] in HOME_TASKS for c in changes):
            result["message"] = "家园任务已保存"
        return result

    def display(self, payload, *, values=None):
        farm = payload.get("farm")
        if not farm and payload.get("last_farm"):
            last = self.display({"farm": payload["last_farm"]}, values=values)
            return {**payload, "last_farm": last["farm"]}
        if not farm:
            return payload
        if values is None:
            values = self.values
        order = values["Home.Inventory.Order"]
        low = int(values["Home.Inventory.Low"])
        totals = {}
        for s in farm["stock"]:
            totals[s["item"]] = totals.get(s["item"], 0) + s["quantity"]
        stock = [{**s, "low": 0 < low and totals[s["item"]] <= low} for s in farm["stock"]]
        if order != "original":
            stock.sort(key=lambda s: s["quantity"], reverse=order == "many")
        return {
            **payload,
            "farm": {**farm, "stock": stock, "show_empty": values["Home.Fields.ShowEmpty"]},
        }


class PreviewOnlySettings(HomeSettings):
    """Shared SDK v2 permits the joint solver only on an explicit offline request."""

    explicit_preview = True

    @staticmethod
    def suggestions(farm, values):
        result = {}
        if values.get("AutoFarm.Strategy.Mode") == "manual":
            result["plant"] = decide(farm, Strategy.read(values)).detail
        if values.get("HomeProduction.Materials.Mode") == "manual":
            result["prepare"] = materials(farm, values)
        return result

    @staticmethod
    def projection_error(farm):
        """Keep a malformed or oversized file out of both SDK views and the solver."""
        if not farm:
            return "未取得可核验的家园快照"
        try:
            plots = farm["plots"]
            stacks = [farm[key] for key in ("stock", "pending", "queue")]
            if not plots or len(plots) > 1000 or any(len(rows) > 2000 for rows in stacks):
                return "地块或库存记录数量超出工作台范围"
            eco = farm.get("economy") or {}
            numbers = [farm["exp"], eco.get("food"), eco.get("level")]
            for rows in stacks:
                numbers.append(sum(s["quantity"] for s in rows))
                for s in rows:
                    numbers.extend((s["item"], s.get("grade"), s["quantity"]))
            for p in plots:
                numbers.extend((p["block"], p["grid"]))
                if c := p["crop"]:
                    numbers.extend((c["grade"], c["remaining"], *c["water"]))
            if any(n is not None and (type(n) is not int or not 0 <= n < 2**53) for n in numbers):
                return "家园数值超出工作台范围"
        except (TypeError, KeyError, AttributeError):
            return "家园记录不完整"
        return ""

    def display(self, payload, *, values=None):
        error = self.projection_error(payload.get("farm"))
        if error:
            return {"unavailable": error}
        return super().display(payload, values=values)

    @staticmethod
    def preview(snapshot, values):
        if "Home.Observer.Interval" in values and snapshot.status != "running":
            raise ConsoleError("设备观测尚未核验或已过期，请等待新快照")
        error = PreviewOnlySettings.projection_error(snapshot.payload.get("farm"))
        if error:
            raise ConsoleError(error)
        plan = HomeSettings.preview(snapshot, values, offline=True)
        return {**plan, "manual": PreviewOnlySettings.suggestions(snapshot.payload["farm"], values)}


def execute_task(name, source, store, live):
    if name == "HomeCheck" and store.tracker:
        view = source.snapshot()
        if view.status != "running" or not view.payload.get("farm"):
            return Result(False, "等待可核验的家园快照")
        report = store.tracker.report(store.values)
        if not report:
            return Result(False, "校准快照已失效")
        scopes = [title for key, title in (("planting", "种植"), ("production", "加工"), ("food", "餐桌"))
                  if store.values["HomeCheck.Scope."+key] and key in report["ages"]]
        changes = report["corrections"]
        detail = "校准 · " + ("、".join(scopes) or "没有可核实的所选项目")
        if "planting" in changes and "种植" in scopes:
            detail += f" · 地块偏差 {changes['planting']} 块"
        return Result(bool(scopes), detail, max(5, report["next"] or 60))
    if name not in HOME_TASKS:
        return inspect_home(name, source.snapshot())
    values = store.values
    farm = source.snapshot().payload.get("farm")
    if not farm:
        return Result(False, "未取得家园快照")
    group = "AutoFarm.Strategy" if name == "AutoFarm" else "HomeProduction.Materials"
    if values[group + ".Mode"] == "joint":
        if store.explicit_preview:
            return Result(True, "联合规划仅在工作台显式试算，未执行游戏操作")
        from .joint import solve_home
        try:
            plan = solve_home(farm, values)
        except ConsoleError as exc:
            return Result(False, str(exc))
        if store.values is not values:
            return Result(True, "求解期间设置已更新，等待重算", 10)
        summary = f"联合规划 · {plan['hours']} 小时预计售额 {plan['value']:,.0f} · "
        if name == "HomeProduction":
            products = "、".join(f"{x['name']} × {x['count']}" for x in plan["sales"][:3])
            return Result(True, summary + (products or "没有可售产物") + " · 仅试算")
        rule = Strategy.read(values)
        if not live or not values["AutoFarm.JointFarm.Follow"]:
            return Result(True, "预演 · " + summary + plan["reason"])
        pick = plan["pick"]
        if not pick and not (rule.collect and farm["pending"]):
            return Result(True, summary + plan["reason"])
        from .garden_actions import dispatch
        # A claim changes the material balance. Never use a pre-claim plan to sow.
        if pick and not 1 <= pick["count"] <= rule.batch:
            return Result(False, "联合规划超出单批上限，停止投种")
        selected = replace(rule, mode="manual", item=pick["item"] if pick else rule.item,
                           batch=pick["count"] if pick else 0)
        return dispatch(source, selected, store, joint=(values, farm))
    if name == "HomeProduction":
        return Result(True, materials(farm, values))
    rule = Strategy.read(values)
    if not live or rule.mode != "manual":
        return Result(True, "预演 · " + decide(farm, rule).detail)
    from .garden_actions import dispatch
    return dispatch(source, rule, store)


def configure(hub, directory: Path | None = None, *, explicit_preview=False):
    for channel in hub.channels:
        inst = channel.instance
        if inst.game != "apas":
            continue
        if getattr(inst, "goal", "home") != "home":
            continue
        device = inst.source == "device"
        identity = inst.device_binding if device else inst.key
        observing = explicit_preview and hub.node is None
        if explicit_preview and device:
            # A standalone farm session may have input authority. Never edit its switches
            # or reuse another host profile's receipts on the same emulator.
            account = hub.node.profiles[inst.key].account if hub.node else None
            identity = ["host-v2", identity, account]
        filename = fingerprint([inst.game, inst.source, identity]) + ".json"
        scheduled = device or (hub.node is not None and hub.mode == "demo")
        # Shared host sessions must never inherit an independent session's input authority.
        live = bool(device and not hub.shared and getattr(getattr(inst, "driver", None), "farm_actions", False))
        if live:
            hub.mode = "automation"
        compact = scheduled and not hub.shared
        settings_type = PreviewOnlySettings if explicit_preview else HomeSettings
        store = settings_type(
            schema(device, scheduled, live, offline=inst.source == "file", compact=compact),
            directory.resolve() / filename if directory else None
        )
        if compact and device:
            from .home_state import HomeClock
            store.tracker = inst.tracker = HomeClock(inst._clock)
        channel.settings = store
        if scheduled:
            journal = store.path.with_suffix(".apas.tasks") if store.path and device else None
            # Demo and offline data never carry over task evidence to real devices.
            kwargs = {"clock": hub.node.clock} if hub.node else {}
            channel.plan = TaskPlan(
                store,
                {**({"HomeCheck": "状态校准"} if compact else TITLES), **HOME_TASKS},
                lambda name, source=inst, settings=store, real=live: execute_task(name, source, settings, real),
                groups=GROUPS, previous=TITLES, guarded=("AutoFarm",) if live else (),
                retired=("CropReview", "HutReview") if compact else (),
                path=journal,
                **kwargs,
            )
            if device and not observing:
                inst.plan = channel.plan
            elif not device:
                hub.node.drivers[inst.key].plan = channel.plan
                if channel.plan.status()["next_run"] is None:
                    # A previously paused demo profile must not reserve a slot on startup.
                    hub.node.profiles[inst.key] = replace(hub.node.profiles[inst.key], enabled=False)
        if device and not observing:
            inst.interval = lambda settings=store: int(settings.values["Home.Observer.Interval"])
    return hub
