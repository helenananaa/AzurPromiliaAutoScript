"""Translate verified APAS counts to the Archive's inventory-window planning model."""
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import json
from math import ceil, isfinite
from urllib.request import urlopen

from autoscript.files import ConsoleError, check
from .garden import SEEDS, Strategy, decide, seed_name
from .home_state import cycle_seconds
from .joint_assets import SITE, assets, local_assets, solve

TZ = timezone(timedelta(hours=8))


@lru_cache(maxsize=2)
def quotes(day):
    try:
        with urlopen(SITE + "/api/home/v1/market", timeout=5) as response:
            packet = json.loads(response.read(1 << 20))
        market = packet["snapshot"]
        check(packet["status"] == "current" and market["date"] == day,
              "行情日期与家园快照不一致，请刷新或改用基础价")
        prices = {"3:" + str(x["itemId"]): x["calculatedPrice"] for x in market["prices"]}
        check(prices and all(type(p) is int and 0 < p < 10**8 for p in prices.values()),
              "今日行情未通过核验")
        return prices
    except ConsoleError:
        raise
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise ConsoleError("今日行情不可用，请稍后重试或选择基础价") from exc


def staffing(stations, profiles, score):
    """One hypothetical specialist per labor type. Never invent account identities."""
    slots, empty, people, species = [], [], [], {}
    compared = set()
    for station in stations:
        building = station["buildId"]
        if not score or building not in {"20141", "20231", "20271", "20201"} or building in compared:
            empty.append(station)
            continue
        compared.add(building)
        profile = profiles["production-" + building]
        labor = profile["laborIds"][0]
        slots.append(dict(profileId=profile["id"], slotInstanceId=station["instanceId"],
                          buildingGuid=station["instanceId"], buildingId=building,
                          buildingName=station["name"], laborIds=[labor], currentStatus="confirmed-empty",
                          hoursPerDay=24, activeSeconds=station["availableSeconds"], needsWorker=False))
        if labor not in species:
            species[labor] = {"labor": [{"id": labor}]}
            people.append(dict(guid=labor, speciesId=labor, displayName="燃火" if labor == "1" else "手工",
                               scores={labor: score}, talents=[], sizeType=None))
    return slots, empty, people, species


def solve_home(farm, values, *, offline=False):
    check(farm and farm.get("economy"), "缺少生产观测，请进入家园并使用新版观察器")
    eco = farm["economy"]
    check(eco["level"] and eco["level"] > 0, "家园等级未知")
    check(eco["stations"], "未核实加工建筑，暂不生成联合建议")
    check(not offline or values["HomeProduction.Joint.Price"] != "market",
          "共享宿主不请求今日行情，请选择基础价或等涨价试算")
    data = local_assets() if offline else assets()
    meta, book = data["farm"], data["recipes"]
    rule = Strategy.read(values)
    opts = {k.split(".")[-1]: v for k, v in values.items() if k.startswith("HomeProduction.Joint.")}
    hours = int(opts["Hours"])
    now = datetime.fromtimestamp(farm["server"], TZ)
    day = (now - timedelta(hours=4)).date()
    reset = datetime.combine(day + timedelta(days=1), datetime.min.time(), TZ) + timedelta(hours=4)
    start = farm["server"] * 1000
    notes = []
    tech = {str(i): lv for i, lv in eco["tech"] if lv is not None}
    stock = {"3:" + str(i): qty for i, qty in eco["stock"]}
    food = eco["food"]
    target = int(opts["Food"])
    check(food is not None or not target, "餐桌余量未知，无法核算饱腹储备")
    # Keep edible stock off the sale list, including any higher-grade cakes.
    cakes = 0
    reserve = max(0, target - (food or 0))
    for r in book["boboCakes"]:
        key, points = r["key"], r["foodRestorePoints"]
        count = stock.pop(key, 0)
        cakes += count * points
        keep = min(count, ceil(reserve / points))
        reserve = max(0, reserve - keep*points)
        if count > keep:
            stock[key] = count - keep
    needed = ceil(max(0, target - (food or 0) - cakes) / book["boboCakes"][0]["foodRestorePoints"])
    wheat = stock.get("3:400101", 0)
    feed_seeds = max(0, ceil((needed * 4 - wheat) / 4))
    stock["3:400101"] = max(0, wheat - needed * 4)
    if needed:
        notes.append(f"需另做普通小份波波饼 {needed} 份，优先留麦。")
    fields = Counter()
    occupied = []
    crop_ids = {identity: meta["seedItems"].get(str(item)) for item,identity in SEEDS.items()}
    for plot in farm["plots"]:
        if not plot["available"] or plot["kind"] not in (15, 19):
            continue
        field = "rich" if plot["kind"] == 19 else "dry"
        if crop := plot["crop"]:
            sid = crop_ids.get((crop["name"], crop["grade"]))
            seconds = crop["remaining"]
            if not sid or not seconds or seconds >= hours*3600 or crop["needs_water"] != 0:
                continue
            key, qty = meta["crops"][str(sid)]
            occupied.append(dict(field=field, dueAt=start+seconds*1000, plots=1, rewards={key: qty}))
        fields[field] += 1
    if farm["queue"] or farm["pending"]:
        notes.append("未把小屋排队和待领物计入背包，执行前重新核对。")
    if farm["workers"] != [1, 1, 1]:
        notes.append("农务工位未齐，仅计算现有物料。")
        fields.clear()
        occupied.clear()
    if occupied:
        notes.append(f"按基础产量预估 {len(occupied)} 株已浇水作物到期收获。")
    crops, seeds, items = [], {}, {}
    for row in farm["stock"]:
        item = row["item"]
        sid = meta["seedItems"].get(str(item))
        if not sid or item not in SEEDS or not SEEDS[item][1] or SEEDS[item][1] > int(opts["Grade"]):
            continue
        key = str(sid)
        check(sid not in items and (row["name"], row["grade"]) == SEEDS[item]
              and meta["seedNames"][key] == seed_name(item), "种子身份或品阶不一致")
        available = max(0, row["quantity"] - rule.reserve)
        if item == 310001:
            available = max(0, available - feed_seeds)
        if not available:
            continue
        items[sid] = item
        seeds[key] = available
        crop_key, quantity = meta["crops"][key]
        # Only credit guaranteed base harvest. Do not recycle hypothetical seeds.
        crops.append(dict(seedId=sid, name=seed_name(item), cropKey=crop_key, quantity=quantity,
                          fieldTypes=meta["seedPolicies"][key]["fieldTypes"], needsWater=True,
                          seconds=cycle_seconds(meta, key, tech, data["worker"][1]["_"]),
                          upgrade=0, returnSame=0))
    profiles = {r["id"]: r for r in data["production"]["profiles"]}
    stations = []
    busy = 0
    for i, (building, queued, worker, status) in enumerate(eco["stations"]):
        profile = profiles.get(f"production-{building}")
        if not profile or not any(str(building) in r["allowedBuildIds"] for r in
                                  book["foodRecipes"] + book["craftRecipes"]):
            continue
        available = hours
        if queued != 0 or status != 1:
            busy += 1
            if not queued or opts["Busy"] == "skip" or status not in (1, 4):
                continue
            available -= int(opts["Busy"])
        if available > 0:
            stations.append(dict(buildId=str(building), instanceId=f"station-{i}", name=profile["name"],
                                 availableSeconds=available*3600))
    if busy:
        action = "排除" if opts["Busy"] == "skip" else f"按 {opts['Busy']} 小时后释放估算"
        notes.append(f"忙碌或状态不明的设施 {busy} 座，已知排队设施{action}。")
    check(stations, "暂无可核验的空闲加工设施，等待队列更新")
    products = {r["key"]: r for r in book["foodRecipes"] + book["craftRecipes"]
                if r["kind"] in ("food", "craft") and r["basePrice"] and r.get("group") != "1051"}
    market = quotes(str(day)) if opts["Price"] == "market" else {}
    prices = {k: r["basePrice"] for k, r in products.items()}
    daily = dict(seedInputs=dict(crops=crops, offers=[], openingSeeds=seeds, homeLevel=eco["level"],
                                 nextResetAt=int(reset.timestamp())*1000),
                 ingredientOffers=[], fieldPlan={"available": {"dry": fields["dry"], "rich": fields["rich"]}},
                 laborSatiety=meta["laborSatiety"], feedEfficiency=1, fertileHarvest=meta["fertileHarvest"],
                 window=dict(startAt=start, endAt=start+hours*3600000, standingCrops=occupied))
    score = int(opts["Staff"])
    slots, empty, people, species = staffing(stations, profiles, score)
    costs = dict(jointCatalog=book, basePrices=prices, marketPrices={k:market[k] for k in prices if k in market},
                 openingStock=stock, observedTechLevels=tech, daily=daily, availablePlots=sum(fields.values()),
                 extraEmptyStations=empty, allowFood=True, allowCraft=opts["Craft"],
                 saleBonus35=opts["Price"] == "peak", maxSaleUnits=int(opts["Limit"]) or None,
                 foodGrades={"gold":[4], "purple":[3,4], "all":[1,2,3,4]}[opts["Menu"]])
    # An observed unlock proves its own level requirement, not the player's actual level.
    bonuses = [r for r in data["production"]["technology"] if opts["Bonus"]
               and r["typeId"] in {"10024", "10107", "20090", "22050"}
               and tech.get(r["typeId"], 0) >= r["level"]]
    snapshot = dict(slots=slots, individuals=people, assignmentIndex={"species":species}, productionData=data["production"],
                    homeCollectionData={}, goal={"type":"coin-joint"}, costs=costs,
                    manualPlayerLevel=max([1] + [r["requiredPlayerLevel"] for r in bonuses]),
                    unlockedTechIds=[r["id"] for r in bonuses])
    result = solve(snapshot, data=data)
    check(result.get("objective") == "inventory-window-net", "联合规划模型不匹配")
    plan = result["allocation"]
    if score:
        assigned = sorted({x["buildingName"] + " · " + x["petName"] for x in plan["batchesByAction"]
                           if x.get("petGuid")})
        where = "、".join(assigned) or "不派驻"
        notes.append(f"假设工种评分 {score}，比较 {result['evaluatedAssignments']} 种排班，建议{where}。"
                     f"加工耗粮约 {plan['dailyPlan']['feedPieces']:.2f} 份饼。")
    quantities = Counter()
    for row in plan["cropCycles"].values():
        quantities[items[row["seedId"]]] += row["cycles"]
    ranked = [(i, min(seeds[str(meta["seedItems"][str(i)])], ceil(q-1e-6)))
              for i, q in quantities.most_common() if q > 1e-6]
    if feed_seeds:
        ranked = [(310001, feed_seeds)] + [(i,q) for i,q in ranked if i != 310001]
    pick = None
    reason = "当前方案无需新播种"
    if farm["pending"]:
        reason = "先领取小屋整批产物再重算" if rule.collect else "等待领取小屋产物"
    elif farm["queue"]:
        reason = "小屋有种子排队，暂不追加"
    for item, count in ranked:
        candidate = Strategy("manual", item, min(rule.batch, count), rule.reserve, rule.collect)
        decision = decide(farm, candidate)
        reason = decision.detail
        if decision.count:
            pick = dict(item=item, name=seed_name(item), count=decision.count)
            break
        if feed_seeds or farm["queue"] or farm["pending"]:
            break
    def amount(q):
        check(isinstance(q,(float,int)) and isfinite(q) and 0 <= q < 1e12, "求解数值无效")
        return round(q, 2)
    recipes = Counter()
    for entry in plan["batchesByAction"]:
        recipes[(entry["buildingName"], entry["recipeName"])] += entry["batches"]
    return dict(at=farm["at"], hours=hours, value=amount(result["grossCoins"]),
                plots=sum(fields.values()) - len(occupied), stations=len(stations), food=food, cakes=cakes,
                materials=len(eco["stock"]), need=needed + ceil(plan["craftedBoboCount"] - 1e-6),
                pick=pick, reason=reason, notes=notes,
                seeds=[dict(name=seed_name(i), count=q) for i,q in ranked],
                recipes=[dict(name=name, station=station, count=amount(q)) for (station,name),q in recipes.items()],
                sales=[dict(name=products[x["key"]]["name"], count=amount(x["quantity"]),
                            value=amount(x["revenue"])) for x in plan["salesRows"]])
