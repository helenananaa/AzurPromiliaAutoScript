"""One bounded scheduler visit. Exact stack, quantity and account deltas or stop."""
import time

from autoscript.scheduler import MASTER, Result
from lab.vulkan_layer.farm import (
    HUD, HUT, BOX, inspect_model, label, pages, point, require, same_session, total,
)
from .auto_farm import SessionReader, WheatRun, batch, inventory
from .garden import SEEDS, Strategy, decide, seed_name
from .observer import project

CARD = "/nodeNumberTip/offset/"
PICKER = CARD + "moduleSelectNumGreyNewMobile/"


def available(s, rule):
    fields, hut = inspect_model(s["farm"])
    require(hut.get("status") == 1 and hut["exp"] == 0, "hut not ready")
    decision = decide(project(s["farm"]), rule)
    rows = [row for row in s["farm"]["bag"] if row["item"] == rule.item]
    require(decision.count and len(rows) == 1 and rows[0].get("size") == [2, 2]
            and rows[0].get("allowed") == [1, 3] and rows[0].get("configId"), "unsupported seed")
    free = sum(b["kind"] in (15, 19) and b["status"] == 1 and b["worker"] == 0
               and b["crop"]["seedId"] == 0 and b["crop"]["mainSlot"] == 0 for b in fields)
    require(free > 0, "no free plot")
    return min(decision.count, free), rows[0]["configId"]


def warehouse(s, rule, stock, amount):
    require(pages(s) == BOX and inventory(s) == stock and available(s, rule)[0] == amount,
            "warehouse changed")
    label(s, "/pageHomeCropBox/board/content/txt_title", "种子仓库")
    empty = [int(t["text"]) for t in s["tmp_texts"] if t["active"] and t["hierarchy"]
             and "/cellIconHomeBox(" in t["path"] and t["path"].endswith("/empty/txt_index")]
    require(sorted(empty) == list(range(12)), "warehouse no longer empty")


def strip(s):
    """Anchor the scrolling row by a unique consecutive sequence of inventory quantities."""
    require(pages(s) == BOX and not any("/nodeNumberTip/" in t["path"] for t in s["tmp_texts"]),
            "close quantity dialog")
    cells = sorted((g["pivot720"][0], g["instance_id"]) for g in s["graphics"]
                   if g["active"] and g["path"].endswith("/cellIconHomeBag(Clone)/button")
                   and g.get("pivot720") and abs(g["pivot720"][1] - 620) <= 4
                   and 65 <= g["pivot720"][0] <= 1215)
    numbers = [(t["pivot720"][0], int(t["text"].replace(",", ""))) for t in s["tmp_texts"]
               if t["active"] and t["hierarchy"] and "/cellIconHomeBag(" in t["path"]
               and t.get("pivot720") and abs(t["pivot720"][1]-663) <= 4
               and t["text"].replace(",", "").isdigit()]
    quantities = []
    require(cells and all(126 <= b[0]-a[0] <= 135 for a, b in zip(cells, cells[1:])),
            "unverified strip layout")
    for x, _ in cells:
        matches = [n for px, n in numbers if abs(px-x) < 5]
        require(len(matches) == 1, "missing stack count")
        quantities.append(matches[0])
    bag = s["farm"]["bag"]
    counts = [row["quantity"] for row in bag]
    offsets = [i for i in range(len(bag)) if counts[i:i+len(cells)] == quantities]
    require(len(offsets) == 1, "ambiguous stack order")
    return offsets[0], cells


def dialog(s, rule):
    label(s, CARD+"tex_seedName", seed_name(rule.item))
    numbers = [t["text"].strip(" \u200b") for t in s["tmp_texts"]
               if t["active"] and t["hierarchy"] and t["path"].endswith(PICKER+"inputNum/txt_num")]
    require(len(numbers) == 1 and numbers[0].isdigit(), "missing quantity")
    xy = point(s, CARD+"moduleSolidBtnMiddle/animroot/text", "存入")
    plus = [g["pivot720"] for g in s["graphics"] if g["active"] and g.get("pivot720")
            and g["path"].endswith(PICKER+"BtnAdd")]
    require(len(plus) == 1 and 55 <= plus[0][0]-xy[0] <= 67
            and abs(plus[0][1]-465) <= 4 and abs(xy[1]-514) <= 4, "quantity control moved")
    return int(numbers[0]), tuple(plus[0]), xy


def delta(before, after, rule, amount, config):
    old = inventory(before)
    expected = old.copy()
    expected[rule.item] -= amount
    require(expected[rule.item] >= rule.reserve, "reserve breach")
    if not expected[rule.item]:
        del expected[rule.item]
    actual = {k: v for k, v in inventory(after).items() if v}
    if actual == old:
        return None
    require(actual == expected, "unexpected seed inventory change")
    old_fields, old_hut = inspect_model(before["farm"])
    fields, hut = inspect_model(after["farm"])
    keys = lambda data: {(p["slot"], p["block"], p["grid"]) for p in data}
    require(keys(fields) == keys(old_fields) and hut["slot"] == old_hut["slot"], "farm changed")
    old_crops = {p["slot"]: p["crop"]["seedId"] for p in old_fields}
    planted = [p for p in fields if old_crops[p["slot"]] == 0 and p["crop"]["seedId"] == config]
    require(all((p["crop"].get("cropName"), p["crop"].get("grade")) == SEEDS[rule.item]
                for p in planted), "unexpected grade")
    queue = total(hut["queue"])
    require(set(queue) <= {rule.item}, "queue changed")
    if len(planted) + queue.get(rule.item, 0) == amount:
        return len(planted), queue.get(rule.item, 0)
    return None


def deposit(r, rule):
    initial = r.sample()
    stock = inventory(initial)
    amount, config = available(initial, rule)
    index = next(i for i, row in enumerate(initial["farm"]["bag"]) if row["item"] == rule.item)

    def pair(key):
        a = r.sample()
        warehouse(a, rule, stock, amount)
        value = key(a)
        time.sleep(1.25)
        b = r.sample()
        same_session(a, b)
        warehouse(b, rule, stock, amount)
        require(key(b) == value, "control moved")
        return b, value

    visited = set()
    for _ in range(14):
        _, (start, cells) = pair(strip)
        require(start not in visited, "seed row did not advance")
        visited.add(start)
        if start <= index < start+len(cells):
            r.tap(cells[index-start][0], 620)
            break
        r.scroll_seeds(index > start)
        time.sleep(3)
    else:
        raise ValueError("seed unavailable")
    time.sleep(2.4)
    for n in range(1, amount+1):
        before, (observed, plus, submit) = pair(lambda s: dialog(s, rule))
        require(observed == n, "quantity changed")
        if n < amount:
            r.tap(*plus)
            time.sleep(1.15)
    r.tap(*submit)
    # One commit. Never resubmit on partial replication or timeout.
    last = None
    for _ in range(24):
        time.sleep(1.3)
        after = r.sample()
        same_session(before, after)
        require(pages(after) == BOX, "unexpected overlay")
        status = delta(before, after, rule, amount, config)
        if status is not None and last is not None:
            same_session(last, after)
            planted, waiting = status
            if planted == amount or time.monotonic() >= limit:
                return (f"{seed_name(rule.item)} {stock[rule.item]} → {stock[rule.item]-amount}，"
                        f"保留 {rule.reserve}，已播 {planted}，排队 {waiting}")
        if status is not None and last is None:
            limit = time.monotonic() + 21
        last = after if status is not None else None
    raise ValueError("unconfirmed deposit")


class ScheduledReader(SessionReader):
    def __init__(self, driver, store, rule):
        super().__init__(driver)
        self.store, self.rule = store, rule

    def sample(self):
        s = super().sample()
        self.driver.observer.accept_home(s)
        self.driver.instance.publish_action(s)
        return s

    def _input(self, gesture):
        self.guard()
        values = self.store.values
        expected = getattr(self, "joint_values", None)
        require(self.driver.farm_actions and values[MASTER] and values["AutoFarm.Scheduler.Enable"]
                and (values is expected if expected is not None else Strategy.read(values) == self.rule),
                "task stopped")
        super()._input(gesture)


def dispatch(source, rule, store, *, joint=None):
    phase = "家园核对"
    evidence = []
    try:
        reader = ScheduledReader(source.driver, store, rule)
        if joint:
            reader.joint_values, planned = joint
        s = reader.sample()
        require(pages(s) == HUD, "not on home HUD")
        current_farm = project(s["farm"])
        if joint:
            def key(f):
                return (f["stock"], f["economy"], f["queue"], f["pending"], f["workers"],
                        [(p["block"], p["grid"], p["available"], (p["crop"] or {}).get("name"))
                         for p in f["plots"]])
            if (not 0 <= current_farm["server"] - planned["server"] <= 30
                    or key(planned) != key(current_farm)):
                return Result(True, "联合规划后家园状态已变化，等待重算", 10)
        choice = decide(current_farm, rule)
        pending = batch(s)
        if not choice.count and not (rule.collect and pending[1]):
            return Result(True, choice.detail, choice.review)
        job = WheatRun(reader, claim_existing=True, log=lambda *a, **kw: None)
        phase = "进入耕作小屋"
        reader.visit()
        current = reader.sample()
        require(batch(current) == pending, "different batch")
        if pending[1]:
            phase = "核对领取"
            job.claim(pending, prior=True)
            evidence.append(f"已领 {sum(pending[1].values())} 件，经验 +{pending[2]}")
            if joint:
                job.return_to_hud()
                return Result(True, evidence[0] + " · 领取后重新规划", 10)
        choice = decide(project(reader.sample()["farm"]), rule)
        if choice.count:
            phase = "选择种子"
            reader.navigate(BOX)
            phase = "存入与库存对账"
            evidence.append(deposit(reader, rule))
            job.close(BOX)
        else:
            evidence.append(choice.detail)
        phase = "返回主界面"
        job.return_to_hud()
        return Result(True, " · ".join(evidence), 20 if choice.count else choice.review)
    except Exception:
        # No raw UI strings, paths or tokens in public task history.
        return Result(False, " · ".join(evidence+[phase + "未确认，已暂停自动种地，请核对现场"]))
