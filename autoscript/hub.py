"""ALAS ConsoleHub adaptation for game observation and local preferences."""

from __future__ import annotations

import secrets
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from threading import RLock
from typing import Protocol

from .agent.node import LocalAgent

STATES = {
    "busy": "running",
    "draining": "stopping",
    "blocked": "unknown",
    "idle": "idle",
    "sleeping": "sleeping",
    "queued": "queued",
    "paused": "paused",
    "starting": "starting",
    "failed": "failed",
}


@dataclass(frozen=True)
class Snapshot:
    status: str
    detail: str
    payload: dict = field(default_factory=dict)


class Instance(Protocol):
    key: str
    game: str
    label: str
    source: str

    def snapshot(self) -> Snapshot:
        """Return cached data without performing any device I/O."""
        ...


class Channel:
    """Keep a bounded event history with independent cursors for readers."""

    def __init__(self, instance: Instance, index: int):
        self.instance = instance
        self.settings = None
        self.plan = None
        self._schedule = None
        self.id = index
        self._logs = deque(maxlen=1000)
        self._sequence = 0
        self._revision = ""
        self._view = None
        self._event = None

    def observe(self, row):
        view = self.instance.snapshot()
        status = STATES[row["phase"]] if row else view.status
        summary = {
            "id": self.id,
            "key": self.instance.key,
            "name": self.instance.label,
            "game": self.instance.game,
            "status": status,
            "currentTask": view.detail,
        }
        event = (status, view.detail)
        if event != self._event:
            self.log(status, view.detail)
            self._event = event
        schedule = self.plan.status() if self.plan else None
        if schedule:
            previous = self._schedule["history"] if self._schedule else []
            recent = schedule["history"]
            for receipt in reversed(recent):
                if receipt not in previous:
                    self.log(
                        "idle" if receipt["success"] else "failed",
                        self.plan.titles[receipt["name"]] + " · " + receipt["detail"],
                    )
        self._schedule = schedule
        current = (view, status, self.settings.revision if self.settings else None, schedule)
        if current != self._view:
            self._revision = secrets.token_urlsafe(12)
            self._view = current
        return summary

    def log(self, status, message):
        self._sequence += 1
        self._logs.append(
            {
                "id": self._sequence,
                "level": status,
                "text": message,
                "at": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
        )

    def state(self, summary, after):
        reset = after > self._sequence or after < self._logs[0]["id"] - 1
        entries = [line for line in self._logs if reset or line["id"] > after]
        return {
            **summary,
            "revision": self._revision,
            "source": self.instance.source,
            "payload": self.settings.display(self._view[0].payload)
            if self.settings
            else self._view[0].payload,
            "schedule": self._schedule,
            "config_revision": self.settings.revision if self.settings else None,
            "read_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "logs": {"entries": entries, "cursor": self._sequence, "reset": reset},
        }


class ConsoleHub:
    def __init__(self, instances: list[Instance], *, node: LocalAgent | None = None, demo=False, shared=False):
        bindings = {i.key: i.game for i in instances}
        if not instances or len(bindings) != len(instances):
            raise ValueError("需要唯一的实例标识")
        self.shared = shared
        if node and bindings != {p.id: p.game for p in node.profiles.values() if not shared or p.game == "apas"}:
            raise ValueError("实例和队列不匹配")
        self.mode = "demo" if demo else "readonly"
        self.channels = [Channel(instance, index) for index, instance in enumerate(instances)]
        self.node = node
        self._lock = RLock()

    def preview(self, index, command):
        """Run a read-only draft calculation without holding the hub lock during the solve."""
        from .files import check
        with self._lock:
            check(0 <= index < len(self.channels), "实例不存在")
            channel = self.channels[index]
            store = channel.settings
            preview = getattr(store, "preview", None)
            check(preview and "HomeProduction" in store.schema.panels, "当前实例不支持试算")
            check(store.revision == command["revision"], "设置已更新，请重新加载")
            values = store.values.copy()
            if command["changes"]:
                store.schema.document(values).apply(command["changes"])
                values.update({c["path"]: c["value"] for c in command["changes"]})
            snapshot = channel.instance.snapshot()
        return preview(snapshot, values)

    def calibrate(self, index, command):
        from .files import check
        with self._lock:
            check(not self.shared and 0 <= index < len(self.channels), "该实例不能请求校准")
            store = self.channels[index].settings
            check(getattr(store, "tracker", None), "当前没有可校准的家园观察器")
            check(store.revision == command["revision"], "设置已更新，请重新加载")
            check(not command["changes"], "校准不能同时修改配置")
            store.tracker.request(command["action"].removeprefix("calibrate_"))
            return {"message": "已请求校准，等待下一份有效观测"}

    def config(self, index, command=None):
        with self._lock:
            if not 0 <= index < len(self.channels) or not self.channels[index].settings:
                raise IndexError
            channel = self.channels[index]
            store = channel.settings
            if command is None:
                return {**store.describe(), "name": channel.instance.label}
            plan = channel.plan
            if plan:
                with plan.lock:
                    if plan.active in plan.guarded and any(
                        str(change.get("path", "")).startswith(plan.active + ".")
                        for change in command["changes"] if isinstance(change, dict)
                    ):
                        from .files import ConsoleError
                        raise ConsoleError("操作核验中，请等待本轮结束后再修改任务")
                    result = store.save(command["revision"], command["changes"])
                    plan.changed()
            else:
                result = store.save(command["revision"], command["changes"])
            if plan and any(".Scheduler." in change["path"] for change in command["changes"]):
                if self.node and (not self.shared or self.mode == "demo"):
                    key = channel.instance.key
                    with self.node.synchronized():
                        record = self.node.records[key]
                        if not record.token and not self.node.closing:
                            if channel.plan.status()["next_run"] is None:
                                self.node.pause(key)
                            elif record.phase in ("paused", "sleeping"):
                                self.node.wake(key)
            channel.log(channel._event[0] if channel._event else "idle", result["message"])
            return result

    def read(self, index: int, after: int = -1):
        if not 0 <= index < len(self.channels):
            raise IndexError
        with self._lock:
            nodes = [self.node.status()] if self.node else []
            if nodes and self.shared:
                nodes[0]["profiles"] = [row for row in nodes[0]["profiles"] if row["game"] == "apas"]
            rows = {row["id"]: row for node in nodes for row in node["profiles"]}
            instances = [ch.observe(rows.get(ch.instance.key)) for ch in self.channels]
            return {
                "mode": self.mode,
                "nodes": nodes,
                "instances": instances,
                "view": self.channels[index].state(instances[index], after),
            }
