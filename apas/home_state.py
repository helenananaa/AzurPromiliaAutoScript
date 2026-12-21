"""Per-session home clock. Forecasts are display data, never input to a driver."""

from collections import deque
from functools import lru_cache
from heapq import heappop, heappush
from threading import RLock

from autoscript.files import ConsoleError
from .garden import SEEDS, seed_name
from .joint_assets import fetch

SCOPES = ("planting", "production", "food")
JOBS = ("播种", "浇水", "收割")
MAX_EVENTS = 2048
HORIZON = 3600


@lru_cache(maxsize=1)
def tables():
    farm = fetch("farm")
    farm["stages"] = fetch("worker")[1]["_"]
    production = fetch("production")
    buildings = {p["id"][11:]: p["name"] for p in production["profiles"]
                 if p["id"].startswith("production-")}
    return farm, buildings


def local_tables():
    try:
        return tables()
    except (ConsoleError, OSError, ValueError, EOFError, LookupError):
        return {}, {}


def crop_seconds(stages, *, planting=0, technology=0, watering=0, talent=0):
    """Archive growth formula, basis points, floor each modifier on each stage."""
    def scale(n, rate):
        return n * (10000 - rate) // 10000

    return max(1, sum(scale(scale(scale(t, planting + technology), talent), watering)
                      for t in stages))


def cycle_seconds(meta, sid, tech, stages):
    seconds = meta["seedCycles"][sid]["seconds"]
    reduction = sum(rate for key, rate in meta.get("farmTechnology", ())
                    if (tech.get(str(key)) or 0) > 0)
    return crop_seconds(stages.get(str(seconds), [seconds]), technology=reduction)


def simulate(farm, elapsed, meta):
    """Advance verified timers and FIFO hut stacks. No backpack or random returns credited."""
    elapsed = max(0, min(elapsed, HORIZON))
    workers = farm["workers"]
    tech = {str(k): v for k, v in (farm.get("economy") or {}).get("tech", [])}
    queue = deque([s["item"], s["quantity"]] for s in farm["queue"] if s["quantity"])
    land, events, timeline = [], [], []
    counts = {"planted": 0, "harvested": 0, "watered": 0}
    uncertain = set()
    if not meta:
        uncertain.add("缺少本地作物表，无法推算新一轮生长")
    if any(v is None for v in workers):
        uncertain.add("部分农务工位未知")
    if (farm.get("economy") or {}).get("food") == 0:
        uncertain.add("餐桌余量为零，奇波可能停工，预计作业时间仅供参考")
    if any(tech.get(str(k)) is None for k, _ in meta.get("farmTechnology", ())):
        uncertain.add("未核实的农具改良不计入生长加速")

    def schedule(t, index, action):
        if t <= elapsed + HORIZON:
            heappush(events, (t, index, action))

    def record(t, index, action, name):
        if elapsed and t <= elapsed:
            counts[action] += 1
        elif len(timeline) < 12:
            timeline.append(dict(after=t-elapsed, plot=land[index]["id"], action=action, name=name))

    def duration(item):
        sid = str(meta.get("seedItems", {}).get(str(item), ""))
        policy = meta.get("seedPolicies", {}).get(sid)
        cycle = meta.get("seedCycles", {}).get(sid)
        if not cycle or not policy or item not in SEEDS or not SEEDS[item][1]:
            return None
        return cycle_seconds(meta, sid, tech, meta.get("stages", {})), policy

    for i, p in enumerate(farm["plots"]):
        c = p["crop"]
        row = dict(id=f'{p["block"]}-{p["grid"]}', name=c["name"] if c else None,
                   grade=c["grade"] if c else None, state="empty" if not c else "growing",
                   remaining=None, estimated=False)
        land.append(row)
        if p["kind"] not in (15, 19):
            row["state"] = "unsupported"
            continue
        if not c:
            if p["available"] and workers[0] == 1 and queue:
                schedule(0, i, "plant")
            continue
        if c["state"] == 4:
            row["state"] = "ripe"
            if workers[2] == 1:
                schedule(0, i, "harvest")
        elif c["needs_water"] == 1:
            row["state"] = "dry"
            if workers[1] == 1:
                schedule(0, i, "water")
        elif c["remaining"] and c["needs_water"] == 0:
            row["remaining"] = c["remaining"]
            schedule(c["remaining"], i, "ripe")
        else:
            row["state"] = "unknown"
            uncertain.add("部分作物的有效计时未知")

    # Future events use a separate copy. A future harvest never changes the current projection.
    current = None
    queue_now = None
    processed = 0
    exhausted = None
    while events and processed < MAX_EVENTS:
        t, i, action = heappop(events)
        processed += 1
        if (not elapsed or t > elapsed) and current is None:
            current = [dict(r) for r in land]
            queue_now = sum(n for _, n in queue)
        row = land[i]
        if action == "plant":
            if not queue:
                continue
            item, n = queue[0]
            info = duration(item)
            if not info or (1 if farm["plots"][i]["kind"] == 15 else 3) not in info[1]["fieldTypes"]:
                uncertain.add("队首种子或适用田地未核实，未跳过队首")
                continue
            if n == 1:
                queue.popleft()
                if not queue:
                    exhausted = t
            else:
                queue[0][1] -= 1
            name, grade = SEEDS[item]
            row.update(name=name, grade=grade, estimated=True)
            record(t, i, "planted", seed_name(item))
            if info[1]["needsWater"]:
                row.update(state="dry", remaining=None)
                if workers[1] == 1:
                    schedule(t, i, "water")
            else:
                row.update(state="growing", remaining=t+info[0])
                schedule(t+info[0], i, "ripe")
        elif action == "water":
            item = next((k for k, identity in SEEDS.items()
                         if identity == (row["name"], row["grade"])), None)
            info = duration(item)
            if not info:
                uncertain.add("需水作物品种无法对应本地生长周期")
                continue
            row.update(state="growing", remaining=t+info[0], estimated=True)
            record(t, i, "watered", row["name"])
            schedule(t+info[0], i, "ripe")
        elif action == "ripe":
            row.update(state="ripe", remaining=0, estimated=True)
            if workers[2] == 1:
                schedule(t, i, "harvest")
        elif action == "harvest":
            record(t, i, "harvested", row["name"])
            row.update(state="empty", name=None, grade=None, remaining=None, estimated=True)
            if workers[0] == 1 and queue:
                schedule(t, i, "plant")
    if events:
        uncertain.add("推算事件过多，等待重新校准")
    if current is None:
        current = land
        queue_now = sum(n for _, n in queue)
    for row in current:
        if row["remaining"] is not None:
            row["remaining"] = max(0, row["remaining"] - elapsed)
        row["estimated"] |= bool(elapsed and row["remaining"] is not None)
    return dict(plots=current, queue=queue_now, events=timeline, counts=counts,
                exhausted=None if exhausted is None else max(0, exhausted-elapsed),
                warnings=sorted(uncertain))


def jobs(farm, meta):
    rates = meta.get("laborSatiety", {})
    result = []
    for i, (name, flag) in enumerate(zip(JOBS, farm["workers"], strict=True)):
        period, units = rates.get(str(1001+i), (None, None))
        rate = round(3600 * units / period, 2) if period and flag == 1 else None
        result.append(dict(name=name, assigned=flag, hourly=rate))
    return result


def stations(eco, labels):
    return [dict(name=labels.get(str(build), f"设施 {build}"), queued=q, assigned=worker,
                 state=status) for build, q, worker, status in eco["stations"]]


class HomeClock:
    """One monotonic clock per observer, discarded across invalid samples and restarts."""

    def __init__(self, clock):
        self.clock = clock
        self.lock = RLock()
        self.pending = set()
        self.reset()

    def reset(self):
        with self.lock:
            self.base = {}
            self.corrected = {}
            self.session = None
            self.last = None
            self.heartbeat = None
            self.next_event = None
            self.food_rate = None

    def request(self, scope):
        if scope not in (*SCOPES, "all"):
            raise ConsoleError("校准范围无效")
        with self.lock:
            self.pending.update(SCOPES if scope == "all" else [scope])

    def _deadline(self, values):
        cap = int(values["HomeCheck.Scheduler.SuccessInterval"]) * 60
        deadlines = [self.last+cap]
        for key, (ts, _) in self.base.items():
            if values.get("HomeCheck.Scope."+key, True):
                deadlines.append(ts+cap)
        if self.next_event and values.get("HomeCheck.Scope.planting", True):
            deadlines.append(self.next_event)
        if self.food_rate and "food" in self.base and values.get("HomeCheck.Scope.food", True):
            ts, food = self.base["food"]
            if food:
                deadlines.append(ts+max(30, int(food*3600/self.food_rate)))
        return min(deadlines)

    def due(self, values):
        now = self.clock()
        with self.lock:
            if self.pending or self.last is None or self.heartbeat is None or now-self.heartbeat > 8:
                return True
            if not values["HomeCheck.Scheduler.Enable"]:
                return False
            return now >= self._deadline(values)

    def beat(self):
        with self.lock:
            self.heartbeat = self.clock()

    def observe(self, farm, session, values):
        now = self.clock()
        meta, labels = local_tables()
        eco = farm.get("economy")
        with self.lock:
            if (session != self.session or self.heartbeat is None or now-self.heartbeat > 8
                    or (self.last is not None and abs(farm["server"] - self.server - (now-self.last)) > 8)):
                self.reset()
            self.session = session
            self.server = farm["server"]
            self.heartbeat = self.last = now
            scopes = {s for s in SCOPES if values.get("HomeCheck.Scope."+s, True)}
            if self.pending:
                scopes = self.pending.copy() if self.base else self.pending | scopes
            self.pending.clear()
            if "planting" in scopes:
                old = self.base.get("planting")
                if old:
                    estimate = simulate(old[1], int(now-old[0]), meta)
                    expected = {p["id"]: (p["name"], p["grade"], p["state"]) for p in estimate["plots"]}
                    seen = {p["id"]: (p["name"], p["grade"], p["state"])
                            for p in simulate(farm, 0, meta)["plots"]}
                    self.corrected["planting"] = sum(expected.get(k) != seen.get(k)
                                                     for k in expected.keys() | seen.keys())
                    self.corrected["queue"] = sum(s["quantity"] for s in farm["queue"]) - estimate["queue"]
                self.base["planting"] = (now, farm)
                timers = [p["crop"]["remaining"] for p in farm["plots"]
                          if p["crop"] and p["crop"]["state"] != 4 and p["crop"]["remaining"]]
                active = farm["queue"] or any(p["crop"] and (p["crop"]["needs_water"] or
                             p["crop"]["state"] == 4) for p in farm["plots"])
                self.next_event = now + max(5, min([60, *timers]) if active else min(timers, default=HORIZON))
            if "production" in scopes:
                if eco:
                    new = stations(eco, labels)
                    if "production" in self.base:
                        self.corrected["production"] = new != self.base["production"][1]
                    self.base["production"] = (now, new)
                else:
                    self.base.pop("production", None)
            if "food" in scopes:
                food = eco["food"] if eco else None
                old = self.base.get("food")
                if food is None:
                    self.base.pop("food", None)
                    self.food_rate = None
                else:
                    if old and food > old[1]:
                        self.food_rate = None
                    elif old and now-old[0] >= 30:
                        self.food_rate = (old[1]-food)*3600/(now-old[0]) or None
                    self.base["food"] = (now, food)
            return scopes

    def report(self, values):
        now = self.clock()
        with self.lock:
            if self.heartbeat is None or not 0 <= now-self.heartbeat < 8:
                return None
            base = self.base.copy()
            corrected = self.corrected.copy()
            rate = self.food_rate
            deadline = self._deadline(values) if self.last is not None else None
            pending = sorted(self.pending)
            last = self.last
        if last is None:
            return None
        ages = {k: int(now-t) for k, (t, _) in base.items()}
        cap = int(values["HomeCheck.Scheduler.SuccessInterval"]) * 60
        stale = [k for k in ages if ages[k] >= min(cap, HORIZON)]
        meta, _ = local_tables()
        projection = None
        if "planting" in base and "planting" not in stale:
            farm = base["planting"][1]
            projection = simulate(farm, ages["planting"], meta)
            projection["jobs"] = jobs(farm, meta)
        food = base.get("food", (None, None))[1]
        estimate = None
        if food is not None and rate and "food" not in stale:
            estimate = max(0, round(food - rate * ages["food"]/3600, 1))
        due = deadline or last+cap
        return dict(ages=ages, stale=stale, pending=pending, corrections=corrected,
                    next=max(0, int(due-now)) if values["HomeCheck.Scheduler.Enable"] else None,
                    planting=projection, production=base.get("production", (None, None))[1],
                    food=food, foodEstimate=estimate, foodRate=round(rate, 2) if rate else None)
