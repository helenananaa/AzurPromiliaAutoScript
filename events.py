"""Typed, allowlisted Unity diagnostics. No game input or raw message retention."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    kind: str
    name: str | None = None
    frame: int | None = None
    count: int | None = None


TAG = re.compile(
    r"UITag page=((?:[Pp]age|module)[A-Za-z0-9_]{1,72}), active=(True|False), "
    r"count=(\d{1,4}), cached=(?:Hidden|Visible|None), frame=(\d{1,10})"
)
APPLY = re.compile(
    r"UIApply active=(True|False), cached=(?:Hidden|Visible), "
    r"uiCount=(\d{1,4}), frame=(\d{1,10})"
)
READY = re.compile(
    r"SceneReady scene=(unity_[a-z0-9_]{1,80}), cached=(?:Hidden|Visible|None), "
    r"uiCount=(\d{1,4}), suspend=\d+, frame=(\d{1,10})"
)
VISIBILITY = "[Important]-[[大世界]]-[SceneVisibility] "
FLOW = "[Important]-[GameFlowTask]-"
AIM = "[Important]-[奇波捕获]-RealTimePetCatch"
FIXED = {
    FLOW + "[LogTag.FLOW : [GameFlow]]场景内传送流程开始": "teleport_start",
    FLOW + "[LogTag.FLOW : [GameFlow]]场景内传送流程流程完成": "teleport_complete",
    AIM + "[Enter]: 进入实时瞄准模式": "aim_enter",
    AIM + "[Enter]: CanKiboAim 不满足，进入被拒绝": "aim_rejected",
    AIM + "[TryEnter]: 实例激活中，执行退出": "aim_exit_requested",
}


def parse(message: str) -> Event | None:
    if message.startswith(VISIBILITY):
        body = message[len(VISIBILITY):]
        if m := TAG.fullmatch(body):
            return Event("open" if m[2] == "True" else "close", m[1], int(m[4]), int(m[3]))
        if m := READY.fullmatch(body):
            return Event("scene_ready", m[1], int(m[3]), int(m[2]))
        if m := APPLY.fullmatch(body):
            return Event("world_visible" if m[1] == "True" else "world_hidden",
                         frame=int(m[3]), count=int(m[2]))
        if body.startswith(("UITag ", "SceneReady ", "UIApply ")):
            return Event("unknown_format")
    elif message in FIXED:
        return Event(FIXED[message])
    elif message.startswith(FLOW):
        body = message[len(FLOW):]
        if m := re.fullmatch(r"\[GameFlow\]: \[(\d+)\]切换场景流程开始 \| 当前是否为加载最大值:(?:True|False)", body):
            return Event("scene_start", frame=int(m[1]))
        if m := re.fullmatch(
            r"\[LogTag\.FLOW : \[GameFlow\]\]\[切换场景流程 流程结束\] "
            r"\[帧:(\d+)\] 总计加载时长:\d+ms 切换场景流程完成", body
        ):
            return Event("scene_complete", frame=int(m[1]))
    return None


@dataclass
class Tags:
    """Only SceneVisibility tags, never the full UI stack or a click permission."""

    pages: set[str] | None = None
    last_frame: int = -1
    conflicts: int = 0
    max_count: int = 0

    def feed(self, e: Event):
        if e.kind == "unknown_format" or (e.frame is not None and e.frame < self.last_frame):
            self.pages = None
            self.conflicts += 1
            self.last_frame = -1
            return
        if e.frame is not None:
            self.last_frame = e.frame
        if e.count is None:
            return
        self.max_count = max(self.max_count, e.count)
        if self.pages is None:
            # A single opening or a zero count is an unambiguous anchor.
            if e.kind == "open" and e.count == 1:
                self.pages = {e.name}
            elif e.count == 0 and e.kind != "open":
                self.pages = set()
            return
        if e.kind == "open":
            duplicate = e.name in self.pages
            self.pages.add(e.name)
        elif e.kind == "close":
            duplicate = e.name not in self.pages
            self.pages.discard(e.name)
        else:
            duplicate = False
        if duplicate or len(self.pages) != e.count:
            self.pages = None
            self.conflicts += 1
