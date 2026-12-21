"""Public farm projection and a single shared, read-only poller per device."""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from threading import Event, Lock, Thread

from autoscript.agent.state import fingerprint
from autoscript.hub import Snapshot
from lab.vulkan_layer.farm import Reader, inspect_model, integer, same_session, show

from .tasks import FarmChanges

EXPIRED = "家园快照已过期，等待重新核验"


def _number(value):
    return value if integer(value) else None


def _flag(value):
    return value if type(value) is int and value in (0, 1) else None


def _name(value):
    return value[:48] if isinstance(value, str) and value.strip() else None


def economy_view(raw):
    """Keep only bounded numeric aggregates. Old captures have no economy data."""
    if not isinstance(raw, dict) or raw.get("complete") is not True:
        return None
    result = {}
    for key, width, cap in (("tech", 2, 32), ("stock", 2, 160), ("stations", 4, 64)):
        rows = raw.get(key)
        if not isinstance(rows, list) or len(rows) > cap:
            return None
        result[key] = []
        for row in rows:
            if not isinstance(row, list) or len(row) != width or not integer(row[0]):
                return None
            if any(n is not None and (not integer(n) or n > 2**31-1) for n in row):
                return None
            if key == "stock" and not integer(row[1]):
                return None
            result[key].append(list(row))
    for key in ("level", "food"):
        result[key] = _number(raw.get(key))
    return result


def project(farm):
    """Whitelist display fields, never copy raw UI, device IDs or observer data."""
    summary = show(farm)
    fields, hut = inspect_model(farm)
    crops = {row["slot"]: row for row in summary["crops"]}
    plots = []
    for field in sorted(fields, key=lambda b: (b["block"], b["grid"])):
        row = crops.get(field["slot"])
        plot = {"block": field["block"], "grid": field["grid"], "crop": None,
                "kind": field["kind"], "available": field.get("status", 1) == 1
                and field.get("worker", 0) == 0 and not field["crop"].get("mainSlot")}
        if row:
            plot["crop"] = {
                "name": _name(row["name"]),
                "grade": _number(row["grade"]),
                "state": row["state"],
                "water": [_number(n) for n in row["water"]],
                "needs_water": _flag(row["needs_water"]),
                "worker": _flag(row["worker"]),
                "finish": row["finish"],
                "remaining": row["remaining_s"],
                "progress": row["stage_pct"],
            }
        plots.append(plot)
    stock = [
        {
            "item": s["item"],
            "quantity": s["quantity"],
            "name": _name(s["name"]),
            "grade": _number(s["grade"]),
        }
        for s in summary["stock"]
    ]

    # show() totals by item ID. Preserve the actual order and repeated stacks here.
    def stacks(key):
        return [{"item": s["item"], "quantity": s["quantity"]} for s in hut[key]]

    return {
        "at": summary["at"],
        "server": farm["server"],
        "economy": economy_view(farm.get("economy")),
        "plots": plots,
        "stock": stock,
        "queue": stacks("queue"),
        "pending": stacks("pending"),
        "exp": _number(summary["exp"]),
        "workers": [_flag(v) for v in summary["workers"]],
    }


@dataclass(frozen=True)
class StaticInstance:
    label: str
    view: Snapshot
    key: str = "home"
    source: str = "file"
    game: str = "apas"

    def snapshot(self):
        return self.view


def from_file(path: Path):
    with path.open("rb") as stream:
        data = stream.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError("文件过大")
    raw = json.loads(data.decode("utf-8-sig"))
    if not isinstance(raw, dict):
        raise TypeError("需要单份家园快照")
    farm = project(raw.get("farm", raw))
    return StaticInstance("家园快照", Snapshot("idle", "离线快照", {"farm": farm}))


class LiveInstance:
    """Only the poller calls Reader.sample. Expire successful samples even if ADB hangs."""

    game = "apas"
    source = "device"
    ttl = 8
    tracker = None

    def __init__(self, key, label, adb, serial, *, clock=time.monotonic):
        self.key, self.label = key, label
        self._adb, self._serial, self._clock = adb, serial, clock
        self.device_binding = fingerprint([serial])
        self.interval = lambda: 2
        self.plan = None
        self.changes = FarmChanges()
        self._stop = Event()
        self._lock = Lock()
        self._last = None
        self._view = Snapshot("starting", "正在连接观察器")
        self._thread = Thread(target=self._run, daemon=True, name=f"observer-{key}")

    def read_sample(self):
        return Reader(self._adb, self._serial).sample()

    def _project_view(self, sample):
        farm = project(sample["farm"])
        if self.tracker:
            self.tracker.observe(farm, (sample["pid"], sample["sampled_tid"]), self.plan.store.values)
        return Snapshot(
            "running", "家园已核验",
            {"farm": farm, "backend": "null_trial",
             "generation": sample["generation"],
             "sampled_at": datetime.now().astimezone().isoformat(timespec="seconds")},
        )

    def publish_action(self, sample):
        """A scheduled visit runs on the poller thread. Publish its verified reads too."""
        if self._last and sample["generation"] > self._last["generation"]:
            same_session(self._last, sample)
            view = self._project_view(sample)
            with self._lock:
                self._view, self._started = view, self._clock()

    def poll(self):
        started = self._clock()
        try:
            sample = self.read_sample()
            # Reader validates uptime, foreground, process, scene and renderer.
            # Retain only clock/session markers for the next coherence check.
            marker = {
                k: sample[k] for k in ("pid", "sampled_tid", "frame", "generation", "monotonic_ms")
            }
            if not all(integer(n) for n in marker.values()):
                raise ValueError("invalid observer counters")
            marker["farm"] = {"server": sample["farm"]["server"]}
            if self._last and self._last["pid"] == marker["pid"]:
                same_session(self._last, marker)
            view = self._project_view(sample)
            if self._last is None or self._last["pid"] != marker["pid"]:
                self.changes = FarmChanges()
            self._last = marker
        except (OSError, subprocess.SubprocessError):
            view = Snapshot("error", "设备或观察器连接失败，请检查 ADB 与游戏进程")
        except (ValueError, TypeError, LookupError, AttributeError, ArithmeticError, RecursionError):
            view = Snapshot("unknown", "未能核验家园，请检查前台、空渲染观察器和快照时效")
        if self.tracker and view.status != "running":
            self.tracker.reset()
        with self._lock:
            self._view, self._started = view, started

    def predict_between_checks(self):
        """Caller must first prove the same device and game process are alive."""
        if not self.tracker or not self._last or self.tracker.due(self.plan.store.values):
            return False
        if self.plan.enabled and self.plan.status()["phase"] == "pending":
            return False
        self.tracker.beat()
        return True

    def snapshot(self):
        with self._lock:
            if self.tracker and self._view.status == "running":
                report = self.tracker.report(self.plan.store.values)
                if report:
                    if self._clock() - self._started >= self.ttl:
                        # Deliberately omit farm: no projected state can authorize any game task.
                        payload = {"home_state": report, "sampled_at": self._view.payload["sampled_at"]}
                        if report["planting"] and not report["stale"]:
                            payload["last_farm"] = self._view.payload["farm"]
                        return Snapshot("idle", "按上次校准推算中", payload)
                    return Snapshot("running", self._view.detail, {**self._view.payload, "home_state": report})
            if self._view.status == "running" and self._clock() - self._started >= self.ttl:
                return Snapshot("unknown", EXPIRED)
            return self._view

    def _run(self):
        while not self._stop.is_set():
            self.poll()
            if self.plan and not self._stop.is_set():
                view = self.snapshot()
                if view.status == "running" and self.plan.enabled:
                    self.changes.observe(view.payload["farm"], self.plan)
                    self.plan.tick()
                else:
                    self.changes = FarmChanges()
            self._stop.wait(self.interval())

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._thread.join()
