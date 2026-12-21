"""Three bounded navigation actions on the verified 1280x720 CN layout. No rewards or purchases."""

from __future__ import annotations

import subprocess
import time

from autoscript.files import ConsoleError, check
from lab.vulkan_layer.farm import Reader, label, pages, point

from .null_observer import advanced

LOGIN = "/pagePlatformLogin/moduleLogin/board/mainUi/startBtn"
HOME = "/moduleMainCityBtnFunc(Clone)/content/TopLeft/cellBtnHome/offset/rotation/scale/clickArea"
TIP = "/moduleCommonTipSmall/contentRoot/"
CONFIRM = TIP + "btnGroup/btn_confirm/animroot/bg/sorting/text"


def visible(s):
    check(
        all(
            s.get(key) is False
            for key in (
                "graphics_truncated",
                "tmp_texts_truncated",
                "texts_truncated",
                "buttons_truncated",
            )
        ),
        "页面信息不完整",
    )
    result = pages(s) | pages({"tmp_texts": s["texts"], "graphics": s["buttons"]})
    for group in ("graphics", "tmp_texts", "texts", "buttons"):
        for row in s[group]:
            path = row["path"]
            if "/pageCommonCutIn/" in path or ("/pageFps/" in path and "/pageFps/BakeTime" not in path):
                raise ConsoleError("过渡动画或浮层未结束")
    return result - {"pageCommonCutIn", "pageFps"}


def graphic(s, suffix):
    matches = [g for g in s["graphics"] if g["path"].endswith(suffix) and g["active"]]
    check(len(matches) == 1 and matches[0].get("instance_id"), "目标图形不唯一")
    return matches[0]


def near(xy, x, y):
    check(
        isinstance(xy, (list, tuple))
        and len(xy) == 2
        and all(type(v) is int for v in xy)
        and abs(xy[0] - x) <= 4
        and abs(xy[1] - y) <= 4,
        "页面布局已变化",
    )


def login_key(s):
    check(visible(s) == {"pagePlatformLogin"}, "非开始旅程页面")
    button = graphic(s, LOGIN)
    # This login canvas reports 1706x960 units, unlike the in-world HUD.
    near(button.get("pivot720"), 853, 502)
    text = label(s, LOGIN + "/Text", "开始旅程")
    return (text, button["instance_id"]), (638, 556)


def home_key(s, leave):
    check(visible(s) == {"pageMainCity"} and s["farm"]["inHome"] == int(leave), "家园场景不符")
    button = graphic(s, HOME + ("_ExitHome" if leave else ""))
    xy = button.get("pivot720")
    near(xy, 211, 179)
    return button["instance_id"], tuple(xy)


def confirm_key(s, leave):
    check(
        visible(s) == {"pageMainCity", "pageCommonTip"} and s["farm"]["inHome"] == int(leave),
        "家园提示未确认",
    )
    question = "是否要离开家园？" if leave else "是否要进入家园？"
    title = label(s, TIP + "content/scrollview/viewport/verLayout/txt_content", question)
    cancel = label(s, TIP + "btnGroup/btn_cancel/animroot/bg/sorting/text", "取消")
    xy = point(s, CONFIRM, "确认")
    near(xy, 889, 461)
    return (title, cancel, label(s, CONFIRM, "确认")), tuple(xy)


def stable(observer, key, timeout):
    deadline = time.monotonic() + timeout
    before = identity = None
    while time.monotonic() < deadline:
        try:
            sample = observer.sample()
            value, xy = key(sample)
        except (ValueError, TypeError, LookupError, AttributeError, OSError, subprocess.SubprocessError):
            before = identity = None
        else:
            if before and identity == (value, xy) and advanced(before, sample):
                observer.last = sample
                return xy
            before, identity = sample, (value, xy)
        observer.b.sleep(0.65)
    raise ConsoleError("未确认连续两份相同页面或目标，停止导航")


def tap(observer, xy):
    b = observer.b
    b.verify_game()
    reader = Reader(b.adb, b.serial)
    check(reader.pid == b.game_pid, "导航前游戏已重启")
    reader.tap(*xy)


def enter_world(observer, timeout):
    tap(observer, stable(observer, login_key, timeout))
    wait_hud(observer, timeout, None)


def wait_hud(observer, timeout, expected):
    def hud(s):
        state = s["farm"]["inHome"]
        check(state in (0, 1) and (expected is None or state == int(expected)), "场景未切换")
        return home_key(s, bool(state))

    deadline = time.monotonic() + timeout
    stable(observer, hud, timeout)
    while not observer.b.world():
        check(time.monotonic() < deadline, "未核实当前游戏的场景加载完成事件")
        observer.b.sleep(1)


def navigate_home(observer, timeout, *, leave=False):
    tap(observer, stable(observer, lambda s: home_key(s, leave), timeout))
    tap(observer, stable(observer, lambda s: confirm_key(s, leave), min(timeout, 15)))
    wait_hud(observer, timeout, not leave)
