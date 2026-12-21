"""Bounded ordinary-wheat runs on the local MuMu home session. No shopping or bulk seeding."""
from __future__ import annotations

import argparse
import json
import time
from contextlib import ExitStack
from datetime import datetime
from types import SimpleNamespace

from lab.vulkan_layer.farm import (
    BOX, HUB, HUD, HUT, MENU, TZ, Reader, inspect_model, label, navigation_key,
    pages, require, same_session, total,
)
from .mumu import build, running
from .null_navigation import visible

WHEAT = 310001
GRAIN = 400101
GRAINS = range(GRAIN, GRAIN + 5)
SEEDS = range(WHEAT, WHEAT + 5)
RECEIPT = HUT | {"PageHomeReapRewards"}
PARENTS = [
    (BOX, HUT, "pageHomeCropBox"),
    (HUT, HUB, "pageHomeCropPet"),
    (HUB, MENU, "pageHomeCenterNew"),
    (MENU, HUD, "pageMainMenu"),
]


def emit(event, **data):
    print(json.dumps(dict(at=datetime.now(TZ).isoformat(timespec="seconds"),
                          event=event, **data), ensure_ascii=False), flush=True)


def normalize(s):
    # NAV_READ also sees the empty transition root and the diagnostic FPS counter.
    allowed = visible(s)
    clean = s.copy()
    for group in ("graphics", "tmp_texts"):
        clean[group] = [t for t in s[group] if t["path"] != "[UI Root]/pageCommonCutIn"
                        and not t["path"].startswith("[UI Root]/pageFps/BakeTime")]
    require(pages(clean) == allowed, "unverified UI surface")
    return clean


class SessionReader(Reader):
    def __init__(self, driver):
        self.driver = driver
        b = driver.backend
        super().__init__(b.adb, b.serial)
        self.guard()

    def guard(self):
        d = self.driver
        require(d.ready and not d.cancel.is_set() and d.phase == "home"
                and d.backend.game_pid == self.pid, "home session ended")

    def sample(self):
        self.guard()
        s = super().sample()
        require(s["sampled_tid"] == self.driver.observer.last["sampled_tid"], "thread changed")
        return normalize(s)

    def tap(self, x, y):
        self.guard()
        super().tap(x, y)


def inventory(s):
    return total(s["farm"]["bag"], seeds=True)


def batch(s):
    _, hut = inspect_model(s["farm"])
    return hut["slot"], total(hut["pending"]), hut["exp"]


def grain_count(items):
    return sum(items.get(item, 0) for item in GRAINS)


def wheat_work(s):
    """Track at most one in-flight wheat unit. Never edit, reorder or top up a queue."""
    fields, hut = inspect_model(s["farm"])
    growing = [b for b in fields if b["crop"]["seedId"] in range(1, 6)
               or b["crop"].get("cropItem") == 1]
    queued = total(hut["queue"])
    require(len(hut["queue"]) + len(growing) <= 1, "ambiguous wheat work")
    if queued:
        item, count = next(iter(queued.items()))
        require(item in SEEDS and count == 1, "unexpected queued seed")
        return item, None
    if growing:
        b = growing[0]
        c = b["crop"]
        require(c.get("cropName") == "金麦" and c["seedId"] in range(1, 6)
                and c.get("grade") == c["seedId"], "unexpected crop metadata")
        return WHEAT + c["seedId"] - 1, b["slot"]
    return None, None


def preflight(s, remaining, allow_pending, *, continuation=False):
    _, hut = inspect_model(s["farm"])
    require(hut.get("status") == 1 and all(hut.get(k) == 1 for k in
            ("planter", "waterer", "harvester")), "three staffed jobs required")
    require(allow_pending or batch(s)[1:] == ({}, 0), "existing rewards require --claim-existing")
    item, _ = wheat_work(s)
    if item is not None:
        require(continuation, "will not change a pre-existing queue or crop")
    else:
        require(inventory(s).get(WHEAT, 0) > remaining, "leave at least one ordinary wheat seed")


def close_key(s, source, known=None):
    require(pages(s) == source, "unexpected page while closing")
    name = next(n for page, _, n in PARENTS if page == source)
    path = f"[UI Root]/{name}/commonTopBar/Board/top/rightLayout/btn_close"
    matches = [g for g in s["graphics"] if g["active"] and g["path"] == path]
    require(len(matches) == 1 and matches[0]["instance_id"], "missing unique close button")
    g = matches[0]
    if source == MENU:
        # No point projection here. The same top bar must have just closed the hub.
        navigation_key(s, HUB)
        require(known == g["instance_id"], "menu close control changed")
    else:
        require(g.get("pivot720") == [1237, 37], "top bar moved")
    if source == BOX:
        require(not any("/nodeNumberTip/" in t["path"] for t in s["tmp_texts"]),
                "quantity dialog still open")
    return g["instance_id"]


def receipt_key(s, expected):
    require(pages(s) == RECEIPT and batch(s) == (expected[0], {}, 0), "receipt not confirmed")
    rows = [t for t in s["tmp_texts"] if t["active"] and t["hierarchy"]
            and "/PageHomeReapRewards/" in t["path"]]
    require(any(t["text"] == "耕作小屋" for t in rows), "unexpected reward source")
    amounts = [int(t["text"]) for t in rows if t["name"] == "txt_num"]
    require(sorted(amounts) == sorted(expected[1].values()), "receipt item counts differ")
    xp = [t["text"] for t in rows if t["name"] == "txt_addExp"]
    require(xp == [f"+{expected[2]}"] or (not expected[2] and xp in ([], ["0"])),
            "receipt XP differs")
    return label(s, "/txt_Title", "收获物品")


class WheatRun:
    def __init__(self, reader, *, claim_existing=False, log=emit, reopen=None):
        self.r, self.allow, self.log = reader, claim_existing, log
        self.reopen = reopen
        self.round = 0
        self.collected = 0

    def close(self, source, *, receipt=None, known=None):
        if receipt is not None:
            target = HUT
            def key(s):
                return receipt_key(s, receipt)
        else:
            target = next(parent for page, parent, _ in PARENTS if page == source)
            def key(s):
                return close_key(s, source, known)
        a = self.r.sample()
        button = key(a)
        time.sleep(1.3)
        b = self.r.sample()
        same_session(a, b)
        require(key(b) == button, "close target changed")
        self.r.tap(1237, 37)
        time.sleep(3)
        c = self.r.sample()
        same_session(b, c)
        require(pages(c) == target, "close not confirmed")
        return button

    def claim(self, expected, *, prior=False):
        require(expected[1] and (self.allow or set(expected[1]).issubset(GRAINS)),
                "mixed batch requires --claim-existing")
        n = 0 if prior else grain_count(expected[1])
        require(prior or n > 0, "wheat not in reward batch")
        self.log("claim_pending", round=self.round, items=expected[1], exp=expected[2], prior=prior)
        self.r.collect(expected_batch=expected)
        time.sleep(2)
        self.close(RECEIPT, receipt=expected)
        self.collected += n
        self.log("receipt_verified", round=self.round, wheat=n, exp=expected[2], prior=prior)

    def await_seed(self, item):
        """Wait on the HUD. At most one cold recheck, strictly without another deposit."""
        first = self.r.sample()
        stock = inventory(first)
        previous = None
        for attempt in range(2):
            deadline = time.monotonic() + 180
            workers = None
            while time.monotonic() < deadline:
                s = first if attempt == 0 and previous is None else self.r.sample()
                if previous is not None:
                    same_session(previous, s)
                require(pages(s) == HUD and inventory(s) == stock and not grain_count(batch(s)[1]),
                        "state changed during queue wait")
                work, slot = wheat_work(s)
                require(work == item, "queue no longer accounts for one wheat seed")
                if slot is not None:
                    self.log("planted", round=self.round, slot=slot, from_queue=True)
                    return s, slot
                active = [b["slot"] for b in inspect_model(s["farm"])[0] if b["worker"] == 1]
                if active != workers:
                    self.log("waiting_for_planter", round=self.round, workers=active)
                    workers = active
                previous = s
                time.sleep(3)
            require(attempt == 0 and self.reopen is not None, "queue stalled, no new deposit")
            self.log("recheck_queue", round=self.round, item=item)
            self.r = self.reopen()
            previous = None
        raise ValueError("queue stalled")

    def return_to_hud(self):
        self.close(HUT)
        button = self.close(HUB)
        self.close(MENU, known=button)

    def grow(self, before, slot, item):
        if slot is None:
            before, slot = self.await_seed(item)
            time.sleep(1.3)
        deadline = time.monotonic() + 1800
        previous = before
        last = None
        identity = None
        settling = None
        seen = False
        while time.monotonic() < deadline:
            s = self.r.sample()
            same_session(previous, s)
            require(pages(s) == HUD, "left home HUD while growing")
            fields, hut = inspect_model(s["farm"])
            require(hut["slot"] == batch(before)[0], "hut changed")
            work, field = wheat_work(s)
            plot = next(b for b in fields if b["slot"] == slot)
            crop = plot["crop"]
            now = s["farm"]["server"]
            position = (plot["block"], plot["grid"])
            if identity is None:
                identity = position
            require(position == identity, "field identity changed")
            signature = (crop["effective"], crop["waterNum"], crop["finishTime"], plot["worker"])
            if signature != last:
                self.log("field", round=self.round, server=now, slot=slot, stage=signature[0],
                         water=signature[1], finish=signature[2], worker=signature[3])
                last = signature
            if crop["seedId"] == 0:
                # The game may enqueue a higher grade seed in the same update as the harvest.
                require(seen, "field cleared before wheat verification")
                if grain_count(batch(s)[1]):
                    self.log("harvest", round=self.round, items=batch(s)[1], next_seed=work)
                    return batch(s)
                if settling is None:
                    settling = time.monotonic() + 12
                require(time.monotonic() < settling, "field cleared without wheat")
                previous = s
                time.sleep(1.3)
                continue
            require((work, field) == (item, slot) and settling is None, "wheat field changed")
            seen = True
            require(not grain_count(batch(s)[1]), "wheat rewards before field cleared")
            previous = s
            remaining = (crop["finishTime"] or now) - now
            time.sleep(max(1.3, min(25, remaining - 5)))
        raise ValueError("growth timed out")

    def plant(self, remaining):
        before = self.r.navigate(BOX)
        preflight(before, remaining, False)
        self.log("deposit_intent", round=self.round, stock=inventory(before)[WHEAT], quantity=1)
        queued = False

        def observe(current):
            nonlocal queued
            _, house = inspect_model(current["farm"])
            if not queued and total(house["queue"]) == {WHEAT: 1}:
                queued = True
                self.log("queued", round=self.round, stock=inventory(current).get(WHEAT))

        result = self.r.wheat(observe, expected_stock=inventory(before))
        require(result["result"] == "planted", "unconfirmed deposit, no retry")
        after = self.r.sample()
        expected = inventory(before)
        expected[WHEAT] -= 1
        require(inventory(after) == expected and wheat_work(after) == (WHEAT, result["slot"]),
                "plant confirmation does not balance")
        self.log("planted", round=self.round, slot=result["slot"], saw_queue=queued)
        self.close(BOX)
        return WHEAT, result["slot"]

    def run(self, rounds):
        require(type(rounds) is int and 1 <= rounds <= 8, "invalid round count")
        initial = self.r.sample()
        require(pages(initial) == HUD, "start on home HUD")
        preflight(initial, rounds, self.allow, continuation=self.allow)
        start = inventory(initial).get(WHEAT, 0)
        used = 0
        self.log("home", rounds=rounds, stock=start, pending=batch(initial)[1])
        self.r.visit()
        for i in range(rounds):
            self.round = i + 1
            s = self.r.sample()
            preflight(s, rounds - i, self.allow, continuation=self.allow or i > 0)
            if batch(s)[1]:
                self.claim(batch(s), prior=True)
            before = self.r.sample()
            preflight(before, rounds-i, False, continuation=self.allow or i > 0)
            require(inventory(before).get(WHEAT, 0) == start-used, "wheat count changed")
            item, slot = wheat_work(before)
            if item is None:
                item, slot = self.plant(rounds-i)
                used += 1
            else:
                self.log("continue_wheat", round=i+1, item=item, slot=slot)
            self.return_to_hud()
            expected = self.grow(before, slot, item)
            self.r.visit()
            current = self.r.sample()
            require(batch(current) == expected, "batch changed on hut entry")
            self.claim(expected)
            final = self.r.sample()
            require(inventory(final).get(WHEAT, 0) == start-used and batch(final)[1:] == ({}, 0),
                    "round does not balance")
            self.log("round_verified", round=i+1, stock=start-used, wheat_total=self.collected)
        self.return_to_hud()
        self.log("completed", rounds=rounds, wheat=self.collected, used=used)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--index", type=int, required=True)
    cli.add_argument("--adb", default="adb")
    cli.add_argument("--manager", default="MuMuManager.exe")
    cli.add_argument("--rounds", type=int, choices=range(1, 9), required=True)
    cli.add_argument("--claim-existing", action="store_true",
                     help="Allow other hut rewards and follow a single existing wheat crop or queue unit")
    cli.add_argument("--confirm-wheat", action="store_true", required=True,
                     help="Launch the null-render session, spend seeds and claim rewards")
    args = cli.parse_args()
    opts = SimpleNamespace(adb=args.adb, manager=args.manager, manage=False, launch_game=False,
                           goal="home", timeout=180, null_render=True, restart_game=False, fps=12)
    with ExitStack() as stack:
        binding = None

        def checked_exit(d):
            emit("cleanup", released=d.safe, restored=d.restored, failure=d.failure)
            require(d.safe and d.restored and d.ready and not d.failure,
                    "session did not finish cleanly")

        def open_home():
            nonlocal binding
            stack.close()
            d = build(opts, args.index)
            require(binding is None or d.binding == binding, "MuMu instance changed")
            binding = d.binding
            stack.callback(checked_exit, d)
            stack.enter_context(running(d, None))
            phase = None
            while not d.finished.wait(0.5):
                if phase != d.phase:
                    phase = d.phase
                    emit("session", phase=phase)
                if d.ready:
                    return SessionReader(d)
            raise ValueError("home session failed")

        WheatRun(open_home(), claim_existing=args.claim_existing, reopen=open_home).run(args.rounds)


if __name__ == "__main__":
    main()
