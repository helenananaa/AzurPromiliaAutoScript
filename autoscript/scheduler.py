# SPDX-License-Identifier: GPL-3.0-only
# Adapted from ALAS 81ccf63 (get_next_task, task_delay, loop) and Headless d6210e3.
"""Single-instance scheduler for bounded, repeatable observations. No device ownership here."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock

from .agent.state import atomic_json, fingerprint
from .files import check, read_json
from .scheduler_contract import validate_alas_scheduler_config

TZ = timezone(timedelta(hours=8))
VERSION = "apas.schedule/v1"
MASTER = "Plan.Scheduler.Enable"


def stamp(second):
    return datetime.fromtimestamp(second, TZ).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Result:
    success: bool
    detail: str
    review_in: int | None = None


def get_next_task(data, now):
    """ALAS pending priority and stable, earliest-first waiting order, zero hoarding."""
    pending, waiting = [], []
    for task in validate_alas_scheduler_config(data):
        if task.enable:
            (pending if task.next_run <= now else waiting).append(task)
    # The trusted registry is already in priority order. No user-defined filter or import.
    waiting.sort(key=lambda task: task.next_run)
    return pending, waiting


def task_delay(task, result, now):
    """Use ALAS's nearest-of rule. A failed task always observes its failure interval."""
    minutes = task.success_interval if result.success else task.failure_interval
    run = [now + timedelta(minutes=int(minutes))]
    if result.success:
        if result.review_in is not None:
            run.append(now + timedelta(seconds=max(1, result.review_in)))
        for clock in task.server_updates:
            hour, minute = map(int, clock.split(":"))
            target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            run.append(target if target > now else target + timedelta(days=1))
    return min(run).replace(microsecond=0)


class TaskPlan:
    """One worker drives tick(). Clients read status, never start work by reading it."""

    def __init__(self, store, titles, execute, *, clock=time.time, path=None,
                 groups=None, previous=None, guarded=(), retired=()):
        self.store = store
        self.titles = titles
        self.groups = groups or {}
        self.previous = previous
        self.retired = frozenset(retired)
        self.guarded = frozenset(guarded)
        self.execute = execute
        self.clock = clock
        self.path = path
        self.lock = RLock()
        self.active = None
        self.fault = ""
        self.history = []
        self.records = {}
        self._last = None
        if path and path.exists():
            self._restore()
        self._update()

    def _restore(self):
        state, _ = read_json(self.path, "任务计划", limit=128 << 10)
        digest = state.pop("checksum", None)
        check(state.get("schema") == VERSION and digest == fingerprint(state), "任务计划校验失败")
        records, history = state.get("tasks"), state.get("history")
        check(isinstance(records, dict) and (records.keys() == self.titles.keys()
              or records.keys() == self.titles.keys() | self.retired
              or (self.previous and records.keys() == self.previous.keys())), "任务记录不匹配")
        for name, row in records.items():
            check(
                isinstance(row, dict)
                and type(row.get("due")) is int
                and 0 <= row["due"] < 253402214400
                and type(row.get("failures")) is int
                and 0 <= row["failures"] <= 3
                and isinstance(row.get("revision"), str),
                "任务时间或失败计数无效",
            )
            if row.pop("inflight", False):
                row["failures"] = 3
        check(isinstance(history, list) and len(history) <= 50, "任务回执无效")
        for item in history:
            check(
                isinstance(item, dict)
                and isinstance(item.get("name"), str)
                and item["name"] in self.titles.keys() | self.retired
                and type(item.get("success")) is bool
                and isinstance(item.get("detail"), str)
                and isinstance(item.get("at"), str)
                and set(item) == {"name", "at", "success", "detail"},
                "任务回执损坏",
            )
        for name in self.retired:
            records.pop(name, None)
        for item in history:
            if item["name"] in self.retired:
                item.update(name="HomeCheck", detail="旧检查记录 · " + item["detail"])
        self.records, self.history, self._last = records, history, digest

    def _commit(self):
        if not self.path or self.fault:
            return
        state = {"schema": VERSION, "tasks": self.records, "history": self.history}
        digest = fingerprint(state)
        if digest == self._last:
            return
        try:
            atomic_json(self.path, {**state, "checksum": digest})
            self._last = digest
        except OSError:
            self.fault = "任务计划写入失败，已暂停，请检查存储后重启"

    def _update(self):
        values = self.store.values
        now = int(self.clock())
        self.enabled = values[MASTER]
        self.config = {}
        for name in self.titles:
            prefix = name + ".Scheduler."
            options = {
                key.removeprefix(prefix): value
                for key, value in values.items()
                if key.startswith(prefix)
            }
            strategy = {k: v for k, v in values.items()
                        if k.startswith(name + ".") and not k.startswith(prefix)}
            revision = fingerprint([options, strategy] if strategy else options)
            rec = self.records.get(name)
            if not rec or rec["revision"] != revision:
                # Editing an interval must not bypass a retry delay or clear a trip.
                preserve = rec and options["Enable"] and rec["failures"]
                rec = self.records[name] = {
                    "due": rec["due"] if preserve else now,
                    "failures": rec["failures"] if preserve else 0,
                    "revision": revision,
                }
            self.config[name] = {
                "Scheduler": {
                    **options,
                    "Command": name,
                    "NextRun": datetime.fromtimestamp(rec["due"], TZ),
                    "Enable": options["Enable"] and rec["failures"] < 3,
                }
            }
        self.revision = fingerprint([self.enabled, [self.records[n]["revision"] for n in self.titles]])

    def changed(self):
        with self.lock:
            self._update()
            self._commit()

    def task_call(self, name):
        """Adapt ALAS task_call(force_call=False). Never bypass a pause or failure delay."""
        with self.lock:
            if name in self.retired:
                name = "HomeCheck"
            row = self.records[name]
            now = int(self.clock())
            if (
                not self.enabled
                or self.fault
                or self.active == name
                or row["failures"]
                or not self.config[name]["Scheduler"]["Enable"]
                or row["due"] <= now
            ):
                return False
            row["due"] = now
            self._update()
            self._commit()
            return not self.fault

    def _order(self):
        return get_next_task(self.config, datetime.fromtimestamp(self.clock(), TZ))

    def tick(self):
        """Begin at most one task. Finish an in-flight verification before honoring pause."""
        with self.lock:
            self._update()
            if self.active or not self.enabled or self.fault:
                return
            pending, _ = self._order()
            if not pending:
                return
            task = pending[0]
            name = task.command
            record = self.records[name]
            if name in self.guarded:
                record["inflight"] = True
                self._commit()
                if self.fault:
                    return
            self.active = name
        try:
            result = self.execute(name)
            if (
                not isinstance(result, Result)
                or type(result.success) is not bool
                or not isinstance(result.detail, str)
                or not 1 <= len(result.detail) <= 300
                or (
                    result.review_in is not None
                    and (type(result.review_in) is not int or not 0 < result.review_in <= 86400 * 365)
                )
            ):
                raise ValueError("task did not return evidence")
        except Exception:  # noqa: BLE001 - a failed task cannot strand the remaining plan
            # Never publish raw device or filesystem exceptions to clients.
            result = Result(False, "任务异常，未能核验结果")
        with self.lock:
            self.active = None
            now = datetime.fromtimestamp(self.clock(), TZ)
            if self.records[name] is record:
                record.pop("inflight", None)
                record["failures"] = (0 if result.success else
                                      3 if name in self.guarded else record["failures"] + 1)
                record["due"] = int(task_delay(task, result, now).timestamp())
            self.history.append(
                {
                    "name": name,
                    "success": result.success,
                    "detail": result.detail,
                    "at": now.isoformat(timespec="seconds"),
                }
            )
            self.history = self.history[-50:]
            self._update()
            self._commit()

    def status(self):
        with self.lock:
            pending, waiting = self._order()
            names = [t.command for t in pending + waiting]
            rows = []
            for name in names + [n for n in self.titles if n not in names]:
                rec = self.records[name]
                enabled = self.config[name]["Scheduler"]["Enable"]
                state = (
                    "running"
                    if self.active == name
                    else "disabled"
                    if not enabled
                    else ("pending" if name in names[: len(pending)] else "waiting")
                )
                rows.append(
                    {
                        "name": name,
                        "title": self.titles[name],
                        "group": self.groups.get(name, ""),
                        "actions": name in self.guarded,
                        "enabled": enabled,
                        "state": state,
                        "nextRun": stamp(rec["due"]) if enabled else "",
                        "failures": rec["failures"],
                    }
                )
            due = min((self.records[n]["due"] for n in names), default=None)
            phase = (
                "error"
                if self.fault
                else "running"
                if self.active
                else "paused"
                if not self.enabled
                else "blocked"
                if not names
                else "pending"
                if pending
                else "waiting"
            )
            return {
                "phase": phase,
                "enabled": self.enabled,
                "current": self.active,
                "next_run": due if self.enabled and not self.fault else None,
                "tasks": rows,
                "history": list(reversed(self.history)),
                "warning": self.fault,
                "revision": self.revision,
            }
