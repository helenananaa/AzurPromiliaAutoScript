"""APAS equivalent of the ALAS observer progress gate. Snapshots stay in memory."""

from __future__ import annotations

import subprocess
import time

from autoscript.files import ConsoleError, check
from lab.vulkan_layer.farm import PACKAGE, integer
from lab.vulkan_layer.query import read_snapshot


def validate_render(s, pid, fps):
    check(s.get("schema") == "apas.observer/v1" and s.get("pid") == pid, "观察器进程或协议不匹配")
    check(
        s.get("ready") is True
        and s.get("main_thread") is True
        and s.get("thread_name") == "UnityMain"
        and s.get("error_count") == 0
        and all(
            integer(s.get(k)) and s[k] > 0
            for k in ("generation", "frame", "sampled_tid", "monotonic_ms")
        ),
        "观察器主线程或采样状态未就绪",
    )
    render = s.get("render") or {}
    check(
        render.get("backend") == "null_trial"
        and render.get("skip") is True
        and render.get("present_errors") == 0
        and render.get("fps_limit") == fps
        and integer(render.get("draws"))
        and render["draws"] > 0
        and render.get("skipped") == render["draws"],
        "没有核实空渲染及帧率",
    )


def validate(s, pid, uptime, fps):
    validate_render(s, pid, fps)
    check(-0.25 <= uptime - s["monotonic_ms"] / 1000 < 2.0, "观察器快照已过期")


def advanced(a, b):
    return (
        a["pid"] == b["pid"]
        and a["sampled_tid"] == b["sampled_tid"]
        and b["monotonic_ms"] - a["monotonic_ms"] <= 5000
        and all(b[k] > a[k] for k in ("generation", "frame", "monotonic_ms"))
        and b["render"]["draws"] >= a["render"]["draws"]
    )


class NullObserver:
    def __init__(self, backend, fps):
        self.b = backend
        self.fps = fps
        self.last = None

    def sample(self):
        b = self.b
        s = read_snapshot(b.adb, b.serial, PACKAGE, b.game_pid, timeout=3)
        b.verify_game()
        uptime = float(b.shell("null-uptime", "cat", "/proc/uptime").split()[0])
        validate(s, b.game_pid, uptime, self.fps)
        self._check_sequence(s)
        return s

    def _check_sequence(self, s):
        if self.last:
            check(
                s["sampled_tid"] == self.last["sampled_tid"]
                and all(s[k] >= self.last[k] for k in ("generation", "frame", "monotonic_ms"))
                and s["render"]["draws"] >= self.last["render"]["draws"],
                "观察器线程或采样序列改变",
            )

    def accept_home(self, s):
        # Reader.sample has already checked uptime, foreground, and the home model.
        validate_render(s, self.b.game_pid, self.fps)
        self._check_sequence(s)
        self.last = s

    def progress(self, timeout):
        deadline = time.monotonic() + timeout
        previous = self.last
        while time.monotonic() < deadline:
            try:
                current = self.sample()
            except (
                OSError,
                ValueError,
                TypeError,
                LookupError,
                AttributeError,
                subprocess.SubprocessError,
            ):
                previous = None
            else:
                if previous and advanced(previous, current):
                    self.last = current
                    return current
                previous = current
            self.b.sleep(0.6)
        raise ConsoleError("等待空渲染观察器连续有效快照超时")

    def summary(self):
        s = self.last
        if s is None:
            return None
        return {
            "backend": "null_trial",
            "fps": self.fps,
            "generation": s["generation"],
            "frame": s["frame"],
            "skipped": s["render"]["skipped"],
        }
