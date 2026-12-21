"""Inspect home crops. Optional bounded UI trial on the tested 1280x720 home layout."""
import argparse
import json
import subprocess
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

if __package__:
    from .query import read_snapshot
else:
    from query import read_snapshot

PACKAGE = "com.manjuu.promilia"
ACTIVITY = PACKAGE + "/com.unity3d.player.UnityPlayerActivity"
TZ = timezone(timedelta(hours=8))


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def integer(val):
    return type(val) is int and val >= 0


def total(items, *, seeds=False):
    require(isinstance(items, list), "missing item list")
    counts = Counter()
    for row in items:
        require(integer(row.get("item")) and row["item"] and integer(row.get("quantity")),
                "invalid item or quantity")
        if seeds:
            require(row.get("seed") == 1 and row.get("type") == 3, "unverified seed stack")
        counts[row["item"]] += row["quantity"]
    return dict(sorted(counts.items()))


def inspect_model(f):
    require(f and f.get("schema") == 1 and not f.get("truncated"), "farm snapshot unavailable")
    require(f.get("hasStore") == 1 and f.get("hasBag") == 1 and f.get("inHome") == 1,
            "enter your home to verify the scene")
    data = f.get("buildings")
    require(isinstance(data, list) and data, "no home buildings")
    houses = [b for b in data if b.get("house") == 1 and b.get("kind") == 16]
    plots = [b for b in data if b.get("field") == 1 and b.get("kind") in (15, 19, 54)]
    require(len(houses) == 1 and len(plots) + 1 == len(data), "ambiguous building roles")
    # IsHomeStoreDatasInit was false even in the loaded scene. Check independent counts.
    require(len(plots) == f.get("sceneFields") and plots, "store and scene disagree")
    for k in (15, 19, 54, 16):
        require(sum(b["kind"] == k for b in data) == f.get("kind" + str(k)), "building count mismatch")
    require(len({b["slot"] for b in data}) == len(data) and
            all(integer(b.get("slot")) and b["slot"] for b in data), "unstable slot IDs")
    require(all(integer(b.get("block")) and integer(b.get("grid")) for b in plots)
            and len({(b["block"], b["grid"]) for b in plots}) == len(plots), "invalid plot identity")
    require(integer(f.get("server")) and f["server"] > 0, "server clock unavailable")
    for b in plots:
        c = b.get("crop")
        require(c and integer(c.get("seedId")) and integer(c.get("effective"))
                and c["effective"] in range(5),
                "missing crop state")
        require((c["seedId"] == 0) == (c["effective"] == 0), "inconsistent empty plot")
        if c["seedId"]:
            require(c["seedId"] == c.get("configId"), "crop configuration mismatch")
            require(integer(c.get("finishTime")) and integer(c.get("stateStartTime")),
                    "missing timer")
    return plots, houses[0]


def show(f):
    plots, hut = inspect_model(f)
    bag = total(f.get("bag"), seeds=True)
    queue = total(hut.get("queue"))
    rewards = total(hut.get("pending"))
    now = f["server"]
    growing = []
    for b in plots:
        c = b["crop"]
        if not c["seedId"]:
            continue
        start, end = c["stateStartTime"], c["finishTime"]
        row = dict(slot=b["slot"], block=b["block"], grid=b["grid"], seed=c["seedId"],
                   name=c.get("cropName"), grade=c.get("grade"), state=c["effective"],
                   water=[c.get("waterNum"), c.get("waterMax")], needs_water=c.get("needsWater"),
                   worker=b.get("worker"), finish=None, remaining_s=None, stage_pct=None)
        if end:
            row.update(finish=datetime.fromtimestamp(end, TZ).isoformat(), remaining_s=max(0, end-now))
            # Stage 2 is followed by a separate pre-harvest timer. Never claim
            # an overall percentage based on just the current stage's start.
            stage_end = end if c["effective"] == 3 else (
                end-c["preTime"] if c["effective"] == 2 and integer(c.get("preTime")) else 0)
            if c["effective"] == c["state"] and 0 < start <= now < stage_end:
                row["stage_pct"] = round(100 * (now-start) / (stage_end-start), 2)
        growing.append(row)
    return dict(at=datetime.fromtimestamp(now, TZ).isoformat(), plots=len(plots),
                no_seed=len(plots)-len(growing), mature=sum(b["state"] == 4 for b in growing),
                crops=sorted(growing, key=lambda b: b["remaining_s"] if b["finish"] else float("inf")),
                bag_types=len(bag), bag_count=sum(bag.values()), bag=bag, queue=queue, pending=rewards,
                stock=[dict(item=i["item"], name=i.get("cropName"), grade=i.get("grade"),
                            quantity=i["quantity"]) for i in f["bag"]],
                exp=hut.get("exp"), workers=[hut.get(k) for k in ("planter", "waterer", "harvester")])


def pages(s):
    # A nested pageShopBtn, pageTitle, etc. is not a page. Include dialogs
    # whose actual page names begin with an upper-case P as well.
    result = set()
    for kind in ("tmp_texts", "graphics"):
        for t in s.get(kind, []):
            root, _, tail = t["path"].partition("/")
            page = tail.split("/", 1)[0] if root == "[UI Root]" else root
            if page.lower().startswith("page") or page == "loading":
                result.add(page)
    return result


def label(s, suffix, expected):
    matches = [t for t in s["tmp_texts"] if t["path"].endswith(suffix)
               and t["text"] == expected and t["active"] and t["hierarchy"]]
    require(len(matches) == 1, "expected one active label: " + expected)
    return matches[0]["instance_id"]


def check_read(s, pid, uptime):
    require(s.get("ready") and s.get("main_thread") and s.get("pid") == pid and
            s.get("schema") == "apas.observer/v1" and s.get("error_count") == 0,
            "missing observer or process mismatch")
    r = s.get("render", {})
    require(r.get("backend") == "null_trial" and r.get("present_errors") == 0 and
            r.get("skip") and r.get("draws") == r.get("skipped") and r["draws"] > 0,
            "not a healthy null trial")
    require(-0.25 <= uptime - s["monotonic_ms"]/1000 < 2.0, "stale snapshot")
    require("loading" not in pages(s), "scene loading")
    inspect_model(s.get("farm"))


def same_session(a, b):
    require(a["sampled_tid"] == b["sampled_tid"] and b["generation"] > a["generation"]
            and b["monotonic_ms"] > a["monotonic_ms"] and b["frame"] > a["frame"]
            and b["farm"]["server"] >= a["farm"]["server"], "stale or changed session")


EMPTY_REWARD = "收获箱空空如也，暂时还没有产物哦"


def stale_hut_key(s):
    """Only refresh a confirmed empty view with a nonempty model."""
    if pages(s) != HUT or s["tmp_texts_truncated"]:
        return None
    _, hut = inspect_model(s["farm"])
    pending = total(hut["pending"])
    if not sum(pending.values()) or not integer(hut.get("exp")):
        return None
    if any(t["active"] and ("/cellHomeCropReward(" in t["path"] or t["text"] == "一键收取")
           for t in s["tmp_texts"]):
        return None
    try:
        tip = label(s, "/moduleHomeRewardPanel/tabGroup_reward/2/on/tex_condition", EMPTY_REWARD)
        title = label(s, "/moduleStationBuildingTop/root/txt_buildingName", "耕作小屋")
    except ValueError:
        return None
    return hut["slot"], pending, hut["exp"], tip, title


def collect_key(s):
    require(not s["tmp_texts_truncated"] and pages(s) == {"pageMainCity", "pageHomeCropPet"},
            "open the cultivation hut and dismiss overlays")
    _, hut = inspect_model(s["farm"])
    pending = total(hut["pending"])
    require(pending and sum(pending.values()) > 0 and integer(hut.get("exp")), "nothing to collect")
    require(not any(t["active"] and t["text"] == EMPTY_REWARD for t in s["tmp_texts"]),
            "empty reward panel")
    quantities = [int(t["text"]) for t in s["tmp_texts"] if t["active"] and t["hierarchy"]
                  and "/cellHomeCropReward(" in t["path"] and t["path"].endswith("/txt_num")]
    require(sorted(quantities) == sorted(pending.values()), "reward UI disagrees with model")
    button = label(s, "/rewardBoxModule/Content/HarvestStates/TipsRoot/tex_reward", "一键收取")
    label(s, "/moduleStationBuildingTop/root/txt_buildingName", "耕作小屋")
    exp_path = "/moduleHomeExpPreview/Root/txt_expValue"
    # A zero-XP harvest (e.g. a regrowing tree) hides the whole preview.
    if hut["exp"] or any(t["path"].endswith(exp_path) for t in s["tmp_texts"]):
        label(s, exp_path, str(hut["exp"]))
    return (hut["slot"], button, pending, hut["exp"])


def ready_to_collect(s):
    """Ignore a delayed UI refresh. A mismatch must never cause a tap."""
    if pages(s) != HUT or s["tmp_texts_truncated"]:
        return False
    _, hut = inspect_model(s["farm"])
    if not hut.get("pending"):
        return False
    try:
        collect_key(s)
    except ValueError:
        return False
    return True


HUD = {"pageMainCity"}
MENU = HUD | {"pageMainMenu"}
HUB = HUD | {"pageHomeCenterNew"}
HUT = HUD | {"pageHomeCropPet"}
BOX = HUT | {"pageHomeCropBox"}


def navigation_key(s, target):
    """Return the single permitted navigation tap for an exact source page."""
    require(not s["tmp_texts_truncated"], "partial UI")
    current = pages(s)
    if current == HUD and target == MENU:
        levels = [t for t in s["tmp_texts"] if t["active"] and "moduleMainCityHome" in t["path"]
                  and t["path"].endswith("/txt_level") and t["text"].isdigit()]
        require(len(levels) == 1, "not the home HUD")
        return levels[0]["instance_id"], 61, 49
    if current == MENU and target == HUB:
        return label(s, "/btn_bottom/root/unlock/txt", "家园中枢"), 372, 651
    if current == HUT and target == HUB:
        key = stale_hut_key(s)
        require(key is not None, "no stale reward view")
        return key, 1237, 38
    if current == HUB and target == HUT:
        suffix = "/plantBtn/btn_root/title/txt_title"
        x, y = point(s, suffix, "耕作小屋")
        require(abs(x - 754) < 8 and abs(y - 660) < 8, "unexpected hut layout")
        return label(s, suffix, "耕作小屋"), 754, 625
    if current == HUT and target == BOX:
        suffix = "/btn_box/lable/txt_name"
        x, y = point(s, suffix, "种子管理")
        require(abs(x - 1160) < 8 and abs(y - 687) < 8, "unexpected warehouse layout")
        return label(s, suffix, "种子管理"), 1160, 640
    raise ValueError("unexpected screen; no navigation")


def wheat_key(s):
    # Only this tested screen and stack pattern. A table can scroll and reuse
    # cells, so this is a bounded trial, not an arbitrary seed selector.
    require(not s["tmp_texts_truncated"] and pages(s) == {
        "pageMainCity", "pageHomeCropPet", "pageHomeCropBox"}, "unexpected warehouse UI")
    label(s, "/pageHomeCropBox/board/content/txt_title", "种子仓库")
    texts = [t for t in s["tmp_texts"] if t["active"] and t["hierarchy"]]
    empty = [int(t["text"]) for t in texts if "/cellIconHomeBox(" in t["path"]
             and t["path"].endswith("/empty/txt_index")]
    require(sorted(empty) == list(range(12)), "warehouse slots not all empty")
    plots, hut = inspect_model(s["farm"])
    require(hut.get("queue") == [] and hut.get("pending") == [] and hut.get("planter") == 1
            and hut.get("status") == 1, "hut not ready")
    require(any(b["kind"] == 15 and b["status"] == 1 and b["worker"] == 0
                and b["crop"]["seedId"] == 0 and b["crop"]["mainSlot"] == 0 for b in plots),
            "no candidate plot")
    bag = s["farm"]["bag"]
    known = total(bag, seeds=True)
    require(known.get(310001, 0) > 0 and bag[0].get("item") == 310001
            and bag[0].get("configId") == 1 and bag[0].get("cropName") == "金麦"
            and bag[0].get("grade") == 1, "first stack not verified")
    cells = [t for t in texts if "/pageHomeCropBox/" in t["path"]
             and "/cellIconHomeBag(" in t["path"] and t["text"].isdigit()]
    require(all(t.get("pivot720") for t in cells), "seed coordinates unavailable")
    cells.sort(key=lambda t: t["pivot720"][0])
    require(all(abs(t["pivot720"][0] - (123 + i*130.4)) < 5 and
                abs(t["pivot720"][1] - 663) < 5 for i, t in enumerate(cells)), "seed list moved")
    order = [int(t["text"]) for t in cells]
    require(order == [known.get(i) for i in range(310001, 310010)], "unexpected visible seed list")
    return hut["slot"], tuple(t["instance_id"] for t in cells), known


def point(s, suffix, expected):
    instance = label(s, suffix, expected)
    matches = [t for t in s["tmp_texts"] if t.get("instance_id") == instance]
    require(len(matches) == 1 and instance, "ambiguous label instance")
    xy = matches[0].get("pivot720")
    require(xy and len(xy) == 2 and all(integer(v) for v in xy)
            and 10 < xy[0] < 1270 and 10 < xy[1] < 710, "unverified label position")
    return tuple(xy)


def deposit_key(s):
    stable = wheat_key(s)
    label(s, "/nodeNumberTip/offset/tex_seedName", "普通金麦种子")
    text = [t["text"].strip().strip("\u200b") for t in s["tmp_texts"]
            if t["path"].endswith("/nodeNumberTip/offset/moduleSelectNumGreyNewMobile/inputNum/txt_num")
            and t["active"] and t["hierarchy"]]
    require(text == ["1"], "only a single ordinary wheat seed is allowed")
    return stable, point(s, "/nodeNumberTip/offset/moduleSolidBtnMiddle/animroot/text", "存入")


def wheat_change(before, current):
    old, _ = inspect_model(before)
    new, hut = inspect_model(current)
    inventory = total(before["bag"], seeds=True)
    inventory[310001] -= 1
    require(total(current["bag"], seeds=True) == inventory, "unexpected bag delta")
    old_seeds = {b["slot"]: b["crop"]["seedId"] for b in old}
    require({(b["slot"], b["grid"], b["block"]) for b in old} ==
            {(b["slot"], b["grid"], b["block"]) for b in new}, "field IDs changed")
    changed = [b for b in new if old_seeds[b["slot"]] != b["crop"]["seedId"]]
    if changed:
        require(len(changed) == 1 and old_seeds[changed[0]["slot"]] == 0 and
                changed[0]["crop"].get("seedId") == 1 and
                changed[0]["crop"].get("cropName") == "金麦" and hut["queue"] == [],
                "unexpected plot change")
        return "planted", changed[0]["slot"]
    if total(hut["queue"]) == {310001: 1}:
        return "queued", None
    return "in_transit", None


class Reader:
    def __init__(self, adb, serial):
        self.adb, self.serial = adb, serial
        self.pid = int(self.shell("pidof " + PACKAGE))

    def shell(self, cmd):
        return subprocess.check_output([self.adb, "-s", self.serial, "shell", cmd],
                                       timeout=8).decode().strip()

    def sample(self):
        snap = read_snapshot(self.adb, self.serial, PACKAGE, self.pid, timeout=3)
        result = self.shell("cat /proc/uptime; pidof " + PACKAGE +
                            "; dumpsys activity activities | grep topResumedActivity").splitlines()
        require(len(result) == 3 and result[1] == str(self.pid) and ACTIVITY in result[2].split(),
                "foreground changed")
        check_read(snap, self.pid, float(result[0].split()[0]))
        return snap

    def tap(self, x, y):
        self._input(f"tap {int(x)} {int(y)}")

    def scroll_seeds(self, forward):
        self._input("swipe 930 622 490 622 800" if forward else "swipe 490 622 930 622 800")

    def _input(self, gesture):
        # Only the 1280 x 720 landscape MuMu layout used for this experiment.
        cmd = (f'test "$(pidof {PACKAGE})" = "{self.pid}" && '
               f'dumpsys window | grep mCurrentFocus | grep -F "{ACTIVITY}" >/dev/null && '
               'dumpsys window displays | grep "cur=1280x720 " >/dev/null && '
               f'input {gesture} && echo sent')
        require(self.shell(cmd) == "sent", "layout or focus mismatch")

    def navigate(self, target, expected=None):
        a = self.sample()
        key = navigation_key(a, target)
        require(expected is None or key[0] == expected, "navigation context changed")
        time.sleep(1.2)
        b = self.sample()
        same_session(a, b)
        require(navigation_key(b, target) == key, "navigation target moved")
        self.tap(*key[1:])
        for _ in range(8):
            time.sleep(1.1)
            c = self.sample()
            if pages(c) == target and c["generation"] > b["generation"]:
                # The hub can report the new root before its slide-in finishes.
                # Wait for a second stable observation. Never retry the tap.
                time.sleep(1.8)
                d = self.sample()
                same_session(c, d)
                require(pages(d) == target, "screen changed after navigation")
                return d
        raise ValueError("navigation not confirmed; no retry")

    def visit(self, warehouse=False):
        route = [HUD, MENU, HUB, HUT] + ([BOX] if warehouse else [])
        current = pages(self.sample())
        require(current in route, "unexpected page, not starting visit")
        for target in route[route.index(current)+1:]:
            self.navigate(target)

    def collect(self, wait=0, *, expected_batch=None):
        require(type(wait) is int and 0 <= wait <= 1800, "invalid wait")
        deadline = time.monotonic() + wait
        a = self.sample()
        while not ready_to_collect(a):
            require(pages(a) == HUT, "left cultivation hut")
            stale = stale_hut_key(a)
            if stale:
                self.navigate(HUB, expected=stale)
                newer = self.navigate(HUT)
                same_session(a, newer)
                key = collect_key(newer)
                require((key[0], key[2], key[3]) == stale[:3], "batch changed during refresh")
                a = newer
                break
            if not wait:
                break
            require(time.monotonic() < deadline, "nothing confirmed before timeout")
            time.sleep(2.5)
            newer = self.sample()
            same_session(a, newer)
            a = newer
        before = collect_key(a)
        require(expected_batch is None or (before[0], before[2], before[3]) == expected_batch,
                "pending batch changed before collection")
        time.sleep(1.15)
        b = self.sample()
        same_session(a, b)
        require(collect_key(b) == before, "reward target changed")
        self.tap(1000, 648)
        # Never repeat a tap on timeout, partial refresh or a dialog.
        for _ in range(6):
            time.sleep(1.1)
            c = self.sample()
            if c["generation"] <= b["generation"]:
                continue
            _, hut = inspect_model(c["farm"])
            if hut["slot"] == before[0] and hut.get("pending") == [] and hut.get("exp") == 0:
                return dict(result="pending_cleared", previous=before[2], exp=before[3])
        raise ValueError("collection unconfirmed; no retry")

    def wheat(self, observe=None, *, expected_stock=None):
        """Select and deposit exactly one ordinary wheat seed. No bulk buttons."""
        a = self.sample()
        first = wheat_key(a)
        require(expected_stock is None or first[2] == expected_stock, "stock changed before selection")
        require(not any("/nodeNumberTip/" in t["path"] for t in a["tmp_texts"]), "close quantity dialog")
        time.sleep(1.2)
        b = self.sample()
        same_session(a, b)
        require(wheat_key(b) == first and
                not any("/nodeNumberTip/" in t["path"] for t in b["tmp_texts"]), "seed list changed")
        if observe:
            observe(b)
        self.tap(124, 620)
        time.sleep(2.4)
        c = self.sample()
        same_session(b, c)
        original, xy = deposit_key(c)
        require(original == first, "selected stack changed")
        time.sleep(1.2)
        d = self.sample()
        same_session(c, d)
        require(deposit_key(d) == (original, xy), "quantity dialog changed")
        self.tap(*xy)
        changed = False
        for _ in range(25):
            time.sleep(1.05)
            after = self.sample()
            if observe:
                observe(after)
            if after["generation"] <= d["generation"]:
                continue
            if total(after["farm"]["bag"], seeds=True) == first[2] and not changed:
                continue
            changed = True
            state, slot = wheat_change(b["farm"], after["farm"])
            if state == "planted":
                return dict(result=state, slot=slot)
        if changed:
            return dict(result=state, slot=None)
        raise ValueError("deposit unconfirmed; no retry")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--adb", default="adb")
    cli.add_argument("--serial", required=True)
    cli.add_argument("--visit", action="store_true", help="Navigate from the home HUD to the hut before reading/acting")
    cli.add_argument("--wait", type=int, default=0,
                     help="Only with --collect-once: wait up to 1800 seconds for a verified pending batch")
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--collect-once", action="store_true", help="Collect the open hut's pending items once")
    action.add_argument("--wheat-once", action="store_true", help="Deposit one ordinary wheat seed from the verified warehouse")
    args = cli.parse_args()
    if not 0 <= args.wait <= 1800 or (args.wait and not args.collect_once):
        cli.error("--wait requires --collect-once and a value from 0 to 1800 seconds")
    client = Reader(args.adb, args.serial)
    if args.visit:
        client.visit(warehouse=args.wheat_once)
    if args.collect_once:
        result = client.collect(wait=args.wait)
    elif args.wheat_once:
        result = client.wheat()
    else:
        result = show(client.sample()["farm"])
    print(json.dumps(result, ensure_ascii=False, indent=2))
