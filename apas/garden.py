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
MODES = (("manual", "手动策略"), ("joint", "联合规划 · 星原档案室"))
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
        "Mode": Field("策略模板", "联合规划使用家园生产的求解条件，逐批选种。没有可用方案时不投种。", "manual", MODES, evidence=effect),
        "Seed": Field("种子与品阶", "只投选中的物品号。库存不足不购买、不用其他品阶替代。", "310001", OPTIONS, evidence=effect),
        "Batch": Field("每批上限", "单次存入 1–12 颗，按可用库存和候选地块缩减。", "1", bounds=(1, 12), evidence=effect),
        "Reserve": Field("库存保留", "该物品号至少保留的颗数，已入队的种子不计入背包。", "5", bounds=(0, 999999), evidence=effect),
        "Collect": Field("领取收获箱", "一键领取小屋整批产物，包括其他作物。关闭后有待领物时暂停投种。", False,
                         evidence="实机会领取物品" if live else effect),
    })
    groups["JointFarm"] = ("联合规划 · 收播", {
        "Follow": Field("执行联合选种", "默认只试算。仅在授权实机收播且调度开启时，允许按建议投种或领取。", False, evidence=effect),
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
    production["Joint"] = ("联合规划 · 与自动种地共用", {
        "Hours": Field("规划时长", "从本次采样起，按可用田地、种子和设施估算。",
                       "8", tuple((str(h), f"{h} 小时") for h in (2, 4, 8, 12, 24)), evidence=PREVIEW),
        "Price": Field("售价依据", "今日行情只获取公开报价。等涨价按可涨价品种加价 35% 试算。",
                       "base", (("base", "基础价"), ("market", "今日行情"), ("peak", "等涨价试算")), evidence=PREVIEW),
        "Menu": Field("料理范围", "只考虑已核实科技的配方。口粮单独预留。",
                      "gold", (("gold", "两道金菜"), ("purple", "金菜和紫菜"), ("all", "全部已核实料理")), evidence=PREVIEW),
        "Craft": Field("计入工艺品", "仅使用背包现有材料，不预支未来的矿产或牧场产物。", True, evidence=PREVIEW),
        "Bonus": Field("估算科技增产", "只按已读到的增产科技计算期望值。部分空岗加成尚未实测，默认不计。", False, evidence=PREVIEW),
        "Staff": Field("加工派驻假设", "可假设手工、燃火各一只，在磨坊、工作室、料理铺和熔炼铺比较是否值得派驻。只影响试算，不调整工位。",
                       "0", (("0", "按空岗计算"), ("30", "各 30 分"), ("50", "各 50 分"),
                             ("80", "各 80 分")), evidence=PREVIEW),
        "Busy": Field("已有加工队列", "预计释放时间为手动假设，排队中的产物不计入库存。",
                      "skip", (("skip", "排除忙碌设施"), ("2", "预计 2 小时后可用"),
                               ("4", "预计 4 小时后可用"), ("8", "预计 8 小时后可用")), evidence=PREVIEW),
        "Food": Field("饱腹储备目标", "餐桌余额和背包小份波波饼不足时，优先预留普通金麦或建议补种。0 表示不设目标。",
                      "3000", bounds=(0, 999999), evidence=PREVIEW),
        "Grade": Field("最高种子品阶", "只约束新播种子，不替换已种作物。", "1",
                       tuple((str(i), GRADES[i]) for i in range(1, 6)), evidence=PREVIEW),
        "Limit": Field("预计售出件数上限", "0 表示不限。仅供规划，不会实际出售。", "0", bounds=(0, 999999), evidence=PREVIEW),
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
    """Only a resolved item can be passed to the bounded deposit path."""
    if rule.mode != "manual":
        return Decision(0, "尚无联合选种结果，不执行")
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
        return "尚无联合生产结果，未下单"
    name = SEEDS[int(get("Seed"))][0]
    need = int(get("Orders")) * int(get("Cost"))
    short = max(0, need - int(get("Stock")))
    planted = sum(bool(b["crop"] and b["crop"]["name"] == name) for b in farm["plots"])
    queued = sum(q["quantity"] for q in farm["queue"] if SEEDS.get(q["item"], (None,))[0] == name)
    amount = int(get("Yield"))
    extra = max(0, (short + amount - 1) // amount - planted - queued)
    return (f"备料估算 · {name}需求 {need}，现缺 {short}，在田 {planted}、排队 {queued}，"
            f"预计还需播种 {extra} 颗 · 未下单")
