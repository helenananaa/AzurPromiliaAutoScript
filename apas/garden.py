"""Pure home policy and typed settings. Never imports a device or an optimizer."""
from dataclasses import dataclass
from autoscript.settings import Field

HOME_TASKS = {"AutoFarm": "自动种地", "HomeProduction": "家园生产"}
GROUPS = {"AutoFarm": "家园", "HomeProduction": "家园",
          "HomeCheck": "状态检查", "CropReview": "状态检查", "HutReview": "状态检查"}
# Item IDs are not crop configuration IDs. Only 2x2 annual crops go through the hut.
CROPS = {310001: "金麦", 310006: "丰盈玉米", 310011: "脆心红萝", 310016: "新月薯",
         310021: "狼椒", 310026: "红茄", 310031: "水灵瓜", 310036: "糖心包菜",
         310046: "金沙南瓜", 311909: "派派"}
GRADES = ("", "普通", "优质", "卓越", "完美", "臻品")
SEEDS = {base + i: (name, i+1) for base, name in CROPS.items() for i in range(5)}
SEEDS.update({310901: ("月麻", 0), 310902: ("云棉", 0)})


def seed_name(item):
    name, grade = SEEDS[item]
    return GRADES[grade] + name + "种子"


OPTIONS = tuple((str(i), f"{seed_name(i)} · {i}") for i in SEEDS)
MODES = (("manual", "手动策略"), ("joint", "联合最优 · 等待接入"))
PREVIEW = "仅计算计划"


def add_garden_fields(result, live):
    groups = result["AutoFarm"][1]
    effect = "实机会消耗种子" if live else "仅预演"
    scheduler = groups["Scheduler"][1]
    scheduler["Enable"] = Field("启用自动种地", "按计划重复检查，已有该作物或排队种子时不追加。", False, evidence=effect)
    if live:
        for key, help_text in (
            ("SuccessInterval", "到期后重新核对，也会参考预计成熟时间。"),
            ("FailureInterval", "仅用于预演。实机结果未确认会立即暂停，需重新启用。"),
            ("ServerUpdate", "UTC+8 的额外检查时间。"),
        ):
            old = scheduler[key]
            scheduler[key] = Field(old.title, help_text, old.default, old.options, evidence="实机调度")
    groups["Strategy"] = ("种植策略", {
        "Mode": Field("策略模板", "联合策略未接入时停止分派，不回退到手动策略。", "manual", MODES, evidence=effect),
        "Seed": Field("种子与品阶", "只投选中的物品号。库存不足不购买、不用其他品阶替代。", "310001", OPTIONS, evidence=effect),
        "Batch": Field("每批上限", "单次存入 1–12 颗，按可用库存和候选地块缩减。", "1", bounds=(1, 12), evidence=effect),
        "Reserve": Field("库存保留", "该物品号至少保留的颗数，已入队的种子不计入背包。", "5", bounds=(0, 999999), evidence=effect),
        "Collect": Field("领取收获箱", "一键领取小屋整批产物，包括其他作物。关闭后有待领物时暂停投种。", False,
                         evidence="实机会领取物品" if live else effect),
    })
    production = result["HomeProduction"][1]
    production["Materials"] = ("生产备料 · 手动配方", {
        "Mode": Field("策略模板", "仅计算备料，不进行加工、下单或消费。", "manual", MODES, evidence=PREVIEW),
        "Seed": Field("原料对应种子", "按品种统计在田和队列中的作物。", "310001", OPTIONS, evidence=PREVIEW),
        "Orders": Field("计划生产份数", "本轮希望制作的份数。", "1", bounds=(1, 9999), evidence=PREVIEW),
        "Cost": Field("每份原料数量", "手动填写配方消耗。", "1", bounds=(1, 9999), evidence=PREVIEW),
        "Stock": Field("现有原料", "手动填写已收获的可用原料，与种子库存分开计算。", "0", bounds=(0, 999999), evidence=PREVIEW),
        "Yield": Field("预计单株产量", "用于估算补种颗数，实际产量受地块和加成影响。", "4", bounds=(1, 999), evidence=PREVIEW),
    })


@dataclass(frozen=True)
class Strategy:
    mode: str
    item: int
    batch: int
    reserve: int
    collect: bool

    @classmethod
    def read(cls, values):
        def get(key):
            return values["AutoFarm.Strategy." + key]
        return cls(get("Mode"), int(get("Seed")), int(get("Batch")), int(get("Reserve")), get("Collect"))


@dataclass(frozen=True)
class Decision:
    count: int
    detail: str
    review: int | None = None


def decide(farm, rule):
    """Shared policy boundary for preview, live execution and a future joint planner."""
    if rule.mode != "manual":
        return Decision(0, "联合最优策略尚未接入，保留手动参数，不执行")
    name, grade = SEEDS[rule.item]
    label = seed_name(rule.item)
    rows = [s for s in farm["stock"] if s["item"] == rule.item]
    if not rows:
        return Decision(0, f"{label}无库存")
    if len(rows) != 1 or (rows[0]["name"], rows[0]["grade"]) != (name, grade):
        return Decision(0, "种子堆叠或品阶不匹配")
    if farm["pending"]:
        return Decision(0, "等待领取小屋产物" if not rule.collect else "先领取小屋整批产物")
    if farm["workers"] != [1, 1, 1]:
        return Decision(0, "需要播种、浇水、收割三个驻守工位")
    if farm["queue"]:
        return Decision(0, "小屋有种子排队，暂不追加", 45)
    active = [b["crop"] for b in farm["plots"] if b["crop"] and b["crop"]["name"] == name]
    if active:
        seconds = min((c["remaining"] or 15 for c in active), default=15)
        return Decision(0, f"{name}在田 {len(active)} 株，等待收割", max(10, seconds))
    stock = rows[0]["quantity"]
    free = sum(b["crop"] is None for b in farm["plots"])
    count = max(0, min(rule.batch, stock - rule.reserve, free))
    return Decision(count, f"{label} · 库存 {stock} · 保留 {rule.reserve} · 本批 {count} 颗")


def materials(farm, values):
    def get(key):
        return values["HomeProduction.Materials." + key]
    if get("Mode") != "manual":
        return "联合最优策略尚未接入，未下单"
    name = SEEDS[int(get("Seed"))][0]
    need = int(get("Orders")) * int(get("Cost"))
    short = max(0, need - int(get("Stock")))
    planted = sum(bool(b["crop"] and b["crop"]["name"] == name) for b in farm["plots"])
    queued = sum(q["quantity"] for q in farm["queue"] if SEEDS.get(q["item"], (None,))[0] == name)
    amount = int(get("Yield"))
    extra = max(0, (short + amount - 1) // amount - planted - queued)
    return (f"备料估算 · {name}需求 {need}，现缺 {short}，在田 {planted}、排队 {queued}，"
            f"预计还需播种 {extra} 颗 · 未下单")
