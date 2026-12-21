"""Public SDK projections. Only use the observer's whitelisted snapshot and native settings."""

import re
from datetime import datetime

from autoscript_host.sdk_v2 import Cell, Column, Facts, Grid, Page, Resource, Table, Workspace

from . import joint_assets
from .observer import EXPIRED
from .preferences import PreviewOnlySettings

NO_FARM = "未取得可核验的家园快照"
NO_ECONOMY = "缺少完整生产观测，请使用含生产数据的家园快照"
STALE = "设备观测已中断，仅展示上次快照"
STATUS = {
    "running": "观测中", "starting": "连接中", "idle": "空闲", "stopping": "正在停止",
    "stopped": "已停止", "failed": "失败", "error": "连接失败", "unknown": "等待核验",
}


def _fact(key, label, value, unit="", missing="尚未核实"):
    if value is None:
        return Resource(key, label, None, unit, status="unavailable", hint=missing)
    return Resource(key, label, value, unit)


def _table(key, title, rows, **columns):
    return Table(key, title, [Column(k, v) for k, v in columns.items()], rows)


def _name(value):
    # Names from file snapshots are not trusted as free-form public diagnostics.
    if isinstance(value, str) and re.fullmatch(r"[\u3400-\u9fff·]{1,48}", value):
        return value
    return "品种未知"


def _cell(plot):
    grid = f'{plot["block"]}-{plot["grid"]}'
    key = "plot-" + grid
    crop = plot["crop"]
    if not crop:
        return Cell(key, grid + " · 空地", "可用" if plot["available"] else "不可用")
    ripe = crop["state"] == 4
    water = crop["needs_water"]
    parts = ["已成熟" if ripe else "生长中", {1: "需浇水", 0: "无需浇水"}.get(water, "需水未知")]
    if None not in crop["water"]:
        parts.append("浇水 {}/{}".format(*crop["water"]))
    if not ripe and crop["remaining"] is not None:
        parts.append(f'剩余 {crop["remaining"]} 秒' if crop["remaining"] else "等待成熟核验")
    if crop["progress"] is not None:
        parts.append(f'本阶段 {crop["progress"]}%')
    if crop["worker"] == 1:
        parts.append("作业中")
    grade = f' {crop["grade"]} 星' if crop["grade"] is not None else ""
    return Cell(key, f'{grid} · {_name(crop["name"])}{grade}', " · ".join(parts),
                "ok" if ripe else "warn" if water else "normal")


def _home(farm, status, hint):
    cells, components = [], []
    if farm:
        cells = [_cell(p) for p in farm["plots"] if p["crop"] or farm["show_empty"]]
        jobs = [("plant", "播种"), ("water", "浇水"), ("harvest", "收割")]
        workers = [_fact(key, title, {1: "已驻守", 0: "空闲"}.get(flag))
                   for (key, title), flag in zip(jobs, farm["workers"], strict=True)]
        components.append(Facts("hut", "耕作小屋", [
            *workers, _fact("exp", "经验", farm["exp"]),
            _fact("queued", "排队种子", sum(s["quantity"] for s in farm["queue"]), "颗"),
            _fact("pending", "待领取", sum(s["quantity"] for s in farm["pending"]), "件"),
        ]))
    components.insert(0, Grid("plots", "地块 · 区块号与格号", cells))
    return Page("home", "家园农田", components, "Sprout", status, hint)


def _inventory(farm, status, hint):
    seeds = [dict(item=s["item"], name=_name(s["name"]), grade=s["grade"],
                  count=s["quantity"], low=s["low"]) for s in farm["stock"]] if farm else []
    parts = [_table("seeds", "背包种子", seeds, item="物品号", name="作物", grade="品质（星）",
                    count="数量", low="低库存")]
    if farm:
        for key, title in (("queue", "小屋排队"), ("pending", "待领物品")):
            parts.append(_table(key, title, [dict(item=s["item"], count=s["quantity"]) for s in farm[key]],
                                item="物品号", count="数量"))
        eco = farm.get("economy")
        if eco:
            parts.append(_table("materials", "生产库存",
                                [dict(item=i, count=q) for i, q in eco["stock"]],
                                item="物品号", count="数量"))
            parts.append(_table("stations", "加工设施",
                                [dict(building=b, queued=q, worker=w, state=s)
                                 for b, q, w, s in eco["stations"]],
                                building="建筑号", queued="排队数", worker="工位标记", state="状态码"))
            parts.append(_table("tech", "已观测科技", [dict(tech=i, level=v) for i, v in eco["tech"]],
                                tech="科技号", level="等级"))
    return Page("inventory", "库存与生产", parts, "Package", status, hint)


def _resources(farm, status, hint):
    plots = farm["plots"] if farm else []
    crops = [p["crop"] for p in plots if p["crop"]]
    stock = farm["stock"] if farm else []
    eco = farm.get("economy") if farm else None
    cards = []

    def card(key, label, value, unit, icon, *, missing=""):
        if not farm or missing or value is None:
            cards.append(Resource(key, label, None, unit, icon, "unavailable",
                                  (missing or "读数未知") if farm else hint))
        else:
            cards.append(Resource(key, label, value, unit, icon, status, hint))

    card("plots", "农田", len(plots), "块", "Grid")
    card("crops", "在田作物", len(crops), "株", "Sprout")
    card("empty", "空地", len(plots) - len(crops), "块", "Square")
    card("ripe", "已成熟", sum(c["state"] == 4 for c in crops), "块", "Wheat")
    card("thirsty", "需浇水", sum(c["needs_water"] == 1 for c in crops), "块", "Droplets",
         missing="部分作物需水状态未知" if any(c["needs_water"] is None for c in crops) else "")
    card("seeds", "背包种子", sum(s["quantity"] for s in stock), "颗", "Leaf")
    card("inventory", "种子种类", len({s["item"] for s in stock}), "种", "Package")
    card("low", "低库存种子", len({s["item"] for s in stock if s["low"]}), "种", "TriangleAlert")
    card("materials", "生产物料", len(eco["stock"]) if eco else None, "组", "Boxes",
         missing="" if eco else NO_ECONOMY)
    card("stations", "加工设施", len(eco["stations"]) if eco else None, "座", "Factory",
         missing="" if eco else NO_ECONOMY)
    card("food", "餐桌饱腹", eco["food"] if eco else None, "点", "Utensils")
    return cards


def unavailable(reason, components=()):
    return Page("planner", "联合规划", components, "Calculator", "unavailable", reason)


def _manual(suggestions):
    titles = {"plant": "手动种植建议", "prepare": "手动生产建议"}
    return [_fact(k, titles[k], detail) for k, detail in suggestions.items()]


def _planner(farm, values, hint):
    if not farm or hint:
        return unavailable(hint or NO_FARM)
    if "HomeProduction.Joint.Hours" not in values:
        return unavailable("该实例没有家园规划设置")
    price = values["HomeProduction.Joint.Price"]
    budget = "AutoFarm.Strategy." if "AutoFarm.Strategy.Batch" in values else "HomeProduction.SeedBudget."
    facts = [
        _fact("at", "家园时间", farm["at"]),
        _fact("hours", "规划时长", int(values["HomeProduction.Joint.Hours"]), "小时"),
        _fact("price", "售价依据", {"base": "基础价", "peak": "等涨价", "market": "今日行情"}[price]),
        _fact("food", "饱腹目标", int(values["HomeProduction.Joint.Food"]), "点"),
        _fact("batch", "每批上限", int(values[budget + "Batch"]), "颗"),
        _fact("reserve", "每种保留", int(values[budget + "Reserve"]), "颗"),
    ]
    facts.extend(_manual(PreviewOnlySettings.suggestions(farm, values)))
    parts = [Facts("inputs", "当前设置与备料", facts)]
    eco = farm.get("economy")
    if not eco:
        return unavailable(NO_ECONOMY, parts)
    if not eco["level"] or not eco["stations"]:
        return unavailable("缺少家园等级或加工设施", parts)
    if price == "market":
        return unavailable("共享宿主不请求今日行情，请选择基础价或等涨价试算", parts)
    if not joint_assets.cache_present():
        return unavailable(joint_assets.MISSING, parts)
    return Page("planner", "联合规划", parts, "Calculator",
                hint="点击试算查看预计售额、加工批次与播种需求。试算使用当前草稿，不保存或执行。")


def result_page(plan):
    pick = plan["pick"]
    parts = [
        Facts("forecast", "预计售额与资源需求", [
            _fact("at", "家园时间", plan["at"]),
            _fact("hours", "规划时长", plan["hours"], "小时"),
            _fact("value", "预计售额", plan["value"], "币"),
            _fact("plots", "可用田地", plan["plots"], "块"),
            _fact("stations", "可用加工设施", plan["stations"], "座"),
            _fact("materials", "已读物料", plan["materials"], "组"),
            _fact("food", "餐桌饱腹", plan["food"], "点"),
            _fact("cakes", "背包饼可恢复", plan["cakes"], "点"),
            _fact("need", "建议补饼", plan["need"], "份"),
            _fact("next", "下一批", f'{pick["name"]} × {pick["count"]}' if pick else plan["reason"]),
        ]),
        _table("seeds", "建议播种", plan["seeds"], name="种子", count="需求（颗）"),
        _table("recipes", "加工建议", plan["recipes"], station="设施", name="配方", count="批次"),
        _table("sales", "预计销售", plan["sales"], name="商品", count="数量", value="预计售额（币）"),
        _table("notes", "规划假设与限制", [dict(note=n) for n in plan["notes"]], note="说明"),
    ]
    if plan["manual"]:
        parts.append(Facts("manual", "手动策略单独估算", _manual(plan["manual"])))
    return Page("planner", "联合规划", parts, "Calculator",
                hint="售额含已有库存价值，小数为期望量。仅试算，未保存、投种、加工或出售。")


def _device(snapshot, source, alias, farm, preview, writable, hint):
    eco = (farm or {}).get("economy")
    sampled = snapshot.payload.get("sampled_at")
    try:
        sampled = datetime.fromisoformat(sampled).isoformat(timespec="seconds")
    except (TypeError, ValueError):
        sampled = None
    origin = {"file": "离线快照", "demo": "模拟样本", "device": "设备观测"}[source]
    freshness = hint or ("已通过观察器时效核验" if source == "device" else "静态样本，不随时间更新")
    return Page("device", "设备观测", [
        Facts("observation", "数据来源与时效", [
            _fact("device", "设备别名", alias), _fact("source", "来源", origin),
            _fact("status", "观测状态", STATUS.get(snapshot.status, "等待核验")),
            _fact("freshness", "数据新鲜度", freshness),
            _fact("sampled", "采样时间", sampled, missing="没有设备采样时间"),
            _fact("server", "家园时间", farm["at"] if farm else None),
            _fact("level", "家园等级", (eco or {}).get("level") or None),
        ]),
        Facts("capabilities", "可用能力与限制", [
            _fact("settings", "允许保存配置", writable),
            _fact("preview", "支持草稿试算", preview),
            _fact("economy", "完整生产观测", bool(eco)),
            _fact("limits", "共享宿主", "仅观测与预演，无收播、加工、出售或设备控制权限。"),
        ]),
    ], "Monitor")


def workspace(channel, alias, writable, preview):
    instance, store = channel.instance, channel.settings
    snapshot = instance.snapshot()
    values = store.values if store else {}
    payload = store.display(snapshot.payload, values=values) if store else {}
    farm = payload.get("farm")
    if not farm:
        status = "unavailable"
        hint = payload.get("unavailable", NO_FARM) if store else "当前目标未启用家园观测"
        if snapshot.detail == EXPIRED:
            hint = EXPIRED
    elif instance.source == "device" and snapshot.status != "running":
        status, hint = "stale", STALE
    else:
        status, hint = "ok", ""
    return Workspace(
        resources=_resources(farm, status, hint),
        pages=[_home(farm, status, hint), _inventory(farm, status, hint),
               _planner(farm, values, hint), _device(snapshot, instance.source, alias, farm,
                                                      preview, writable, hint)],
        preview=preview,
    )
