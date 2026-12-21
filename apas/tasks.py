"""Household tasks consume the existing verified public projection, never the UI or an ADB path."""

from autoscript.agent.demo import ExampleGame
from autoscript.agent.model import Observation
from autoscript.scheduler import Result
from autoscript.settings import Field
from .garden import HOME_TASKS, add_garden_fields

TITLES = {"HomeCheck": "家园巡检", "CropReview": "作物复查", "HutReview": "小屋核对"}
INTERVALS = tuple((str(i), f"{i} 分钟") for i in (1, 2, 5, 10, 15, 30, 60))
CLOCKS = tuple((t, t) for t in ("00:00", "04:00", "08:00", "20:00"))


def panels(device, live=False):
    result = {
        "Plan": (
            "任务调度",
            {
                "Scheduler": (
                    "实例调度",
                    {
                        "Enable": Field(
                            "启用任务调度", "暂停后停止分派新任务，设备采样和查看不受影响。", not device
                        ),
                    },
                )
            },
        )
    }
    for name, title in {**TITLES, **HOME_TASKS}.items():
        result[name] = (
            title,
            {
                "Scheduler": (
                    "调度计划",
                    {
                    "Enable": Field("启用任务", "关闭并保存，再重新启用可重置失败计数。", name in TITLES),
                        "SuccessInterval": Field(
                            "成功间隔",
                            "作物复查还会参考最早的预计成熟时间。",
                            "1" if not device else "5",
                            INTERVALS,
                        ),
                        "FailureInterval": Field(
                            "失败间隔", "连续三次核验失败后单独暂停该任务。", "1", INTERVALS
                        ),
                        "ServerUpdate": Field(
                            "每日复查时刻",
                            "UTC+8 的额外复查时间，不代表游戏实际重置时间。",
                            "00:00",
                            CLOCKS,
                        ),
                    },
                )
            },
        )
    add_garden_fields(result, live)
    if live:
        result["Plan"][1]["Scheduler"][1]["Enable"] = Field(
            "启用任务调度", "自动种地开启时会真实投种或领取，暂停后保留观测。", False, evidence="实机调度")
    return result


def inspect_home(name, snapshot):
    farm = snapshot.payload.get("farm")
    if not farm or not farm["plots"]:
        return Result(False, "缺少可核验的家园快照")
    crops = [plot["crop"] for plot in farm["plots"] if plot["crop"]]
    if name == "HomeCheck":
        return Result(
            True,
            f"已核对 {len(farm['plots'])} 块田地、{len(crops)} 条作物记录、{len(farm['stock'])} 组种子",
        )
    if name == "CropReview":
        ready = sum(c["state"] == 4 for c in crops)
        water = sum(c["needs_water"] == 1 for c in crops)
        # Use server-relative durations. A zero timer is never evidence of maturity.
        remaining = [c["remaining"] for c in crops if c["state"] != 4 and c["remaining"] is not None]
        if 0 in remaining:
            return Result(False, "倒计时归零但未见成熟标记，等待下一次核验")
        review = max(5, min(remaining)) if remaining else None
        return Result(
            True,
            f"已确认成熟 {ready} 块，需水 {water} 块，未计时 {len(crops) - ready - len(remaining)} 块",
            review,
        )
    if name == "HutReview":
        if farm["exp"] is None or None in farm["workers"]:
            return Result(False, "工位或小屋经验未知")
        queued = sum(s["quantity"] for s in farm["queue"])
        pending = sum(s["quantity"] for s in farm["pending"])
        return Result(
            True,
            f"已驻守 {sum(farm['workers'])}/3，排队 {queued} 颗，待领 {pending} 件，经验 {farm['exp']}",
        )
    raise ValueError("unknown task")


class FarmChanges:
    """Confirm transitions on two consecutive fresh samples from one process.

    Keep only public field positions, growth and stock counters in memory. Never infer
    that an input succeeded from a disappearing crop or an empty reward list.
    """

    def __init__(self):
        self.baseline = {}
        self.previous = {}

    def observe(self, farm, plan):
        def stacks(items):
            return tuple((row["item"], row["quantity"]) for row in items)

        crops = tuple(
            (p["block"], p["grid"], c["name"], c["state"], c["finish"])
            for p in farm["plots"]
            if (c := p["crop"])
        )
        signatures = {
            "CropReview": crops,
            "HutReview": (
                stacks(farm["queue"]),
                stacks(farm["pending"]),
                farm["exp"],
                tuple(farm["workers"]),
            ),
        }
        for name, value in signatures.items():
            if self.previous.get(name) == value:
                if name in self.baseline and self.baseline[name] != value:
                    plan.task_call(name)
                self.baseline[name] = value
        self.previous = signatures


class ScheduledDemo(ExampleGame):
    """Only tick an APAS plan while holding this account's simulated slot."""

    plan = None

    def revision(self):
        return self.plan.revision if self.plan else super().revision()

    def observe(self, token):
        if not self.plan:
            return super().observe(token)
        if token != self.token:
            return Observation("unknown")
        if self.release_at is not None:
            if self.clock() < self.release_at:
                return Observation("draining")
            self.token = None
            state = self.plan.status()
            if state["next_run"] is None:
                return Observation("stopped")
            return Observation("released", state["next_run"], state["revision"])
        self.plan.tick()
        state = self.plan.status()
        if state["next_run"] is None:
            self.token = None
            return Observation("stopped")
        if state["phase"] == "waiting":
            return Observation("idle", state["next_run"], state["revision"])
        return Observation("busy", detail="执行模拟家园巡检")

    def request_yield(self, token, reason):
        if self.plan:
            # All synthetic inspections finish within observe(). No in-flight action remains.
            self.busy_until = self.clock()
        super().request_yield(token, reason)
