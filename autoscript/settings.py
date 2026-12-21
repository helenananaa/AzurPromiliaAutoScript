# SPDX-License-Identifier: GPL-3.0-only
# Adapted 2026-12-20 from wess09/AzurPilot @ c8ddc0c6f06b55f054742f5deb782e45a4aec0ea.
# See webui/UPSTREAM.md for source paths and changes.
"""ALAS metadata form and patch validation, independent of game packages."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from pathlib import Path

from .agent.model import AgentError
from .agent.state import atomic_json, lease
from .files import ConsoleError, check, read_json


@dataclass(frozen=True)
class Field:
    title: str
    help: str
    default: str | bool
    options: tuple[tuple[str, str], ...] = ()
    bounds: tuple[int, int] | None = None
    evidence: str = "仅影响观测"


@dataclass(frozen=True)
class Schema:
    # panel code -> (title, group code -> (title, argument code -> Field))
    panels: dict[str, tuple[str, dict[str, tuple[str, dict[str, Field]]]]]

    @property
    def defaults(self):
        return {
            f"{task}.{group}.{arg}": field.default
            for task, (_, groups) in self.panels.items()
            for group, (_, fields) in groups.items()
            for arg, field in fields.items()
        }

    def get_all_configurable_tasks(self):
        return [(code, title) for code, (title, _) in self.panels.items()]

    def get_task_config_schema(self, task, data, *, writable):
        rows = []
        for group, (title, fields) in self.panels[task][1].items():
            items = []
            for arg, field in fields.items():
                items.append(
                    {
                        "path": f"{task}.{group}.{arg}",
                        "arg": arg,
                        "title": field.title,
                        "help": field.help,
                        "type": "checkbox" if type(field.default) is bool else (
                            "integer" if field.bounds else "select"),
                        "bounds": field.bounds,
                        "value": data[task][group][arg],
                        "options": field.options,
                        "native": False,
                        "editable": writable,
                        "evidence": field.evidence,
                    }
                )
            rows.append({"group_name": group, "group_title": title, "items": items})
        return rows

    def document(self, values):
        data = {}
        for path, default in self.defaults.items():
            task, group, arg = path.split(".")
            data.setdefault(task, {}).setdefault(group, {})[arg] = default
        doc = Document(self, data, True)
        if values:
            doc.apply([{"path": k, "value": v} for k, v in values.items()], loading=True)
        return doc


@dataclass(frozen=True)
class Document:
    schema: Schema
    data: dict
    writable: bool

    def groups(self, task):
        return self.schema.get_task_config_schema(task, self.data, writable=self.writable)

    def panels(self):
        return self.schema.get_all_configurable_tasks()

    def apply(self, changes: list[dict], *, loading=False):
        """Validate the complete patch before changing any value in the fresh in-memory copy."""
        check(self.writable and changes, "配置只读或变更为空")
        seen = set()
        check(isinstance(changes, list) and len(changes) <= (len(self.schema.defaults) if loading else 32),
              "配置列表无效")
        for change in changes:
            check(
                isinstance(change, dict)
                and set(change) == {"path", "value"}
                and isinstance(change["path"], str),
                "配置字段无效",
            )
            path = change["path"]
            check(path in self.schema.defaults and path not in seen, "存在重复或未开放的配置项")
            seen.add(path)
            task = path.split(".")[0]
            item = next(
                (
                    item
                    for group in self.groups(task)
                    for item in group["items"]
                    if item["path"] == path and item["editable"]
                ),
                None,
            )
            check(item is not None, "该配置项已变为只读")
            value = change["value"]
            check(type(value) is type(item["value"]), "参数类型或取值无效")
            if item["type"] == "integer":
                lo, hi = item["bounds"]
                check(value.isascii() and value.isdecimal() and len(value) <= len(str(hi))
                      and lo <= int(value) <= hi and value == str(int(value)),
                      f"{item['title']}须为 {lo} 到 {hi} 的整数")
            else:
                check(item["type"] == "checkbox" or value in dict(item["options"]), "参数类型或取值无效")
        for change in changes:
            task, group, arg = change["path"].split(".")
            self.data[task][group][arg] = change["value"]


class SettingsStore:
    """One store per profile. Hub serialization protects in-memory changes."""

    def __init__(self, schema: Schema, path: Path | None = None):
        self.schema = schema
        self.path = path
        self.revision = "r_" + secrets.token_urlsafe(18)
        self.values = schema.defaults
        self._saved = self._read()
        if self._saved is not None:
            self.schema.document(self._saved)
            self.values.update(self._saved)

    def _read(self):
        if self.path is None or not self.path.exists():
            return None
        data, _ = read_json(self.path, "观测设置", limit=65536)
        check(
            set(data) == {"schema", "values"}
            and data["schema"] == "apas.preferences/v1"
            and isinstance(data["values"], dict),
            "观测设置格式不兼容",
        )
        return data["values"]

    def display(self, payload):
        return payload

    def describe(self):
        doc = self.schema.document(self.values)
        return {
            "revision": self.revision,
            "writable": True,
            "note": "各端同步，保存到本机。" if self.path else "各端同步，服务退出后恢复默认。",
            "panels": [
                {"name": name, "title": title, "groups": doc.groups(name)}
                for name, title in doc.panels()
            ],
        }

    def save(self, revision, changes):
        check(revision == self.revision, "设置已被更新，请重新读取并核对修改")
        self.schema.document(self.values).apply(changes)
        updated = self.values | {c["path"]: c["value"] for c in changes}
        if self.path:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with lease(self.path.with_suffix(".lock")):
                    current = self._read()
                    check(current == self._saved, "配置文件已被其他服务更新，请重启后核对")
                    atomic_json(self.path, {"schema": "apas.preferences/v1", "values": updated})
            except (OSError, AgentError):
                raise ConsoleError("保存失败，请检查目录权限或其他服务占用") from None
            self._saved = updated
        self.values = updated
        self.revision = "r_" + secrets.token_urlsafe(18)
        return {"message": "观测设置已保存", "revision": self.revision}
