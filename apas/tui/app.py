# SPDX-License-Identifier: GPL-3.0-only
# Adapted 2026-12-20 from wess09/AzurPilot @ c8ddc0c6f06b55f054742f5deb782e45a4aec0ea.
# See webui/UPSTREAM.md for source paths and changes.
"""APAS dashboard adapted from the ALAS Textual app. No local game runtime."""

import asyncio
from datetime import datetime

from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Footer, Label, Select

from apas.cli import (
    STATES,
    queue_lines,
    runtime_lines,
    stock_lines,
    summary,
    task_lines,
)
from autoscript.client import Client
from autoscript.files import ConsoleError

from .dialogs import InfoScreen, PlanScreen
from .widgets.config_modal import ConfigModal
from .widgets.log_view import LogView
from .widgets.sidebar import Sidebar
from .widgets.task_table import TaskTable


def fields(farm):
    for plot in farm["plots"]:
        c = plot["crop"]
        if not c and not farm["show_empty"]:
            continue
        key = f"{plot['block']}-{plot['grid']}"
        title = "无种子"
        state = "disabled"
        if c:
            state = "pending" if c["state"] == 4 else "waiting" if c["needs_water"] else "running"
            title = (c["name"] or "未知") + " · " + str(c["grade"] or "—") + " 星"
            if c["progress"] is not None:
                title += f" · {c['progress']:.0f}%"
        yield {
            "name": key,
            "title": title,
            "state": state,
            "enabled": bool(c),
            "nextRun": c["finish"] if c else None,
        }


class ConsoleTUI(App):
    AUTO_FOCUS = "#tasks-datatable"
    CSS_PATH = "theme.tcss"
    TITLE = "APAS"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = (
        Binding("e", "config", "设置"),
        Binding("c", "config", "配置", show=False),
        Binding("t", "tasks", "计划"),
        Binding("d", "device", "设备"),
        Binding("h", "history", "队列"),
        Binding("b", "stock", "库存"),
        Binding("i", "instances", "实例"),
        Binding("left_square_bracket", "previous_instance", "上一个", show=False),
        Binding("right_square_bracket", "next_instance", "下一个", show=False),
        Binding("r", "refresh_data", "刷新"),
        Binding("p", "toggle_scroll", "滚屏", show=False),
        Binding("l", "clear_log", "清屏", show=False),
        Binding("question_mark", "help", "帮助", key_display="?"),
        Binding("f1", "help", "帮助", show=False),
        Binding("q", "quit", "退出", priority=True),
        *(Binding(str(i), f"switch_idx({i})", f"实例{i}", show=False) for i in range(1, 10)),
    )

    def __init__(self, client: Client, index=0):
        super().__init__()
        self.client = client
        self.index = index
        self.packet = None
        self.is_busy = False
        self._epoch = 0
        self._reading = False
        self.cursor = -1

    def compose(self) -> ComposeResult:
        with Horizontal(id="mast"):
            yield Label("APAS", id="brand")
            yield Label("读取中…", id="identity", markup=False)
            yield Label("", id="clock")
        yield Label("", id="activity", markup=False)
        yield Label("", id="summary", markup=False)
        yield Label("", id="feedback", markup=False)
        with Horizontal(id="main-layout"):
            yield Sidebar(id="sidebar")
            with Vertical(id="content-pane"):
                yield TaskTable(id="task-table")
                yield LogView(id="log-view")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#feedback").display = False
        if not self.client.prefix:
            for selector in ("#instances-title", "#instance-list", "#btn-history"):
                self.query_one(selector).display = False
        self.set_interval(1, self._tick)
        self._tick()

    def on_resize(self, event: events.Resize):
        if not self.is_mounted or not self.query("#main-layout"):
            return
        layout = self.query_one("#main-layout")
        layout.set_class(event.size.width < 94, "narrow")
        layout.set_class(event.size.width < 54, "tiny")
        layout.set_class(event.size.height < 17, "short")
        self.query_one("#clock").display = event.size.width >= 66
        self.query_one("#summary").display = event.size.height >= 15

    def check_action(self, action, parameters):
        if not self.client.prefix and action in (
            "history", "instances", "previous_instance", "next_instance", "switch_idx"
        ):
            return False
        if len(self.screen_stack) > 1 or isinstance(self.focused, Select):
            return False
        if action == "config":
            return (
                not self.is_busy
                and self.packet is not None
                and bool(self.packet["view"]["config_revision"])
            )
        return not self.is_busy or action in ("quit", "help")

    def _tick(self):
        if len(self.screen_stack) > 1:
            return
        self.query_one("#clock", Label).update(datetime.now().strftime("%H:%M:%S"))
        if not self.is_busy and not self._reading:
            self._reading = True
            self._load_dashboard(self._epoch, self.index)

    @work(group="data")
    async def _load_dashboard(self, epoch, index):
        try:
            packet = await asyncio.to_thread(self.client.state, index, self.cursor)
            if epoch != self._epoch or self.is_busy or len(self.screen_stack) > 1:
                return
            self.packet = packet
            view = packet["view"]
            farm = view["payload"].get("farm")
            runtime = view["payload"].get("runtime")
            source = {"device": "设备观测", "demo": "模拟演示", "file": "离线快照"}[view["source"]]
            access = "空渲染会话" if runtime and runtime.get("render") == "null_trial" else "游戏只读"
            if packet["mode"] == "automation":
                access = "实机收播已授权"
            self.query_one("#identity", Label).update(
                f"{index + 1} · {view['name']}   {source} · {access}"
            )
            self.query_one("#activity", Label).update(
                STATES[view["status"]]
                + "  ·  "
                + view["currentTask"]
                + ("    " + farm["at"] if farm else "")
            )
            self.query_one("#summary", Label).update(
                summary(farm)
                if farm
                else runtime_lines(runtime)[0]
                if runtime
                else "  ".join(queue_lines(packet)) if self.client.prefix else "等待家园快照"
            )
            sidebar = self.query_one(Sidebar)
            sidebar.update_instances(packet["instances"], view["name"])
            self.query_one("#btn-config").disabled = not view["config_revision"]
            self.query_one("#btn-stock").disabled = not farm
            self.query_one(TaskTable).update_tasks(list(fields(farm)) if farm else [])
            logs = view["logs"]
            widget = self.query_one(LogView)
            if logs["reset"]:
                widget.clear_log()
            entries = [
                {
                    "level": "WARNING" if e["level"] in ("error", "unknown", "failed") else "INFO",
                    "text": f"{e['at'][11:19]}  {STATES[e['level']]} · {e['text']}",
                }
                for e in logs["entries"]
            ]
            self.cursor = logs["cursor"]
            widget.write_entries(entries, self.cursor)
            self.refresh_bindings()
        except ConsoleError as exc:
            if epoch == self._epoch and len(self.screen_stack) == 1:
                self._clear(str(exc))
        finally:
            self._reading = False
            if epoch != self._epoch:
                self._tick()

    def _clear(self, title):
        self.packet = None
        self.cursor = -1
        self.query_one(LogView).clear_log()
        self.query_one(LogView).reset_cursor()
        self.query_one(TaskTable).update_tasks([])
        self.query_one("#identity", Label).update(title)
        for name in ("#summary", "#activity"):
            self.query_one(name, Label).update("")
        self.query_one(Sidebar).update_instances(
            [{"name": label, "status": "unknown"} for label in self.client.labels],
            self.client.labels[self.index],
        )
        self.query_one("#btn-config").disabled = True
        self.query_one("#btn-stock").disabled = True
        self.refresh_bindings()

    def action_refresh_data(self):
        self._tick()

    def action_previous_instance(self):
        self.action_switch_idx((self.index - 1) % len(self.client.labels) + 1)

    def action_next_instance(self):
        self.action_switch_idx((self.index + 1) % len(self.client.labels) + 1)

    def action_switch_idx(self, idx):
        if self.is_busy or idx == self.index + 1 or not 1 <= idx <= len(self.client.labels):
            return
        self.index = idx - 1
        self._epoch += 1
        self._clear("切换中…")
        self._tick()

    def on_sidebar_instance_selected(self, event: Sidebar.InstanceSelected):
        self.action_switch_idx(self.client.labels.index(event.instance_name) + 1)

    def on_sidebar_action_triggered(self, event: Sidebar.ActionTriggered):
        if not self.is_busy:
            {
                "config": self.action_config,
                "history": self.action_history,
                "stock": self.action_stock,
                "refresh": self.action_refresh_data,
            }[event.action]()

    def action_instances(self):
        self.action_history()

    def action_device(self):
        if self.packet:
            view = self.packet["view"]
            runtime = view["payload"].get("runtime")
            lines = runtime_lines(runtime) if runtime else [view["name"], view["currentTask"]]
            self.push_screen(InfoScreen("设备状态 · 本次快照", "\n".join(lines)))

    def action_tasks(self):
        if self.packet:
            plan = self.packet["view"]["schedule"]
            if not plan:
                self.push_screen(InfoScreen("任务计划", "该实例没有可用计划"))
                return
            self.push_screen(PlanScreen("任务计划 · 本次快照", "\n".join(task_lines(plan))),
                             lambda task: self._open_config(self.index, task) if task else None)

    def action_history(self):
        if self.packet:
            self.push_screen(InfoScreen("账号队列 · 本次快照", "\n".join(queue_lines(self.packet))))

    def action_stock(self):
        farm = self.packet["view"]["payload"].get("farm") if self.packet else None
        if farm:
            self.push_screen(InfoScreen("种子库存和耕作小屋 · 本次快照", "\n".join(stock_lines(farm))))

    def action_help(self):
        self.push_screen(
            InfoScreen(
                "APAS 快捷键",
                ("1–9 或 [ ] 切换实例，H 账号队列。\n" if self.client.prefix else "")
                + "E 或回车查看设置，Ctrl+S 核对后保存。\nD 设备状态，T 计划与结果，E 后选择任务调度或单项任务。B 库存，P 滚屏，L 清屏。\n地块编号为区块和格号，进度仅指当前阶段。弹窗内容为打开时的快照。\nQ 仅退出终端，后台服务继续运行。",
            )
        )

    def action_clear_log(self):
        self.query_one(LogView).clear_log()

    def action_toggle_scroll(self):
        self.query_one(LogView).toggle_scroll()

    def on_task_table_task_edit_requested(self, event: TaskTable.TaskEditRequested):
        self.action_config()

    def action_config(self):
        if self.packet and self.packet["view"]["config_revision"] and not self.is_busy:
            self._open_config(self.index)

    @work(group="config", exclusive=True)
    async def _open_config(self, index, task=None):
        self.is_busy = True
        try:
            doc = await asyncio.to_thread(self.client.document, index)
            if self.index == index and len(self.screen_stack) == 1:
                self.push_screen(
                    ConfigModal(doc, initial_task=task),
                    lambda changes: (
                        self._save(index, doc.revision, changes) if changes else self._tick()
                    ),
                )
        except ConsoleError as exc:
            self.notify(str(exc), severity="error", markup=False)
        finally:
            self.is_busy = False

    @work(group="save")
    async def _save(self, index, revision, changes):
        self.is_busy = True
        try:
            result = await asyncio.to_thread(self.client.save, index, revision, changes)
            self.notify(result["message"], markup=False)
        except ConsoleError as exc:
            self.notify(str(exc), severity="error", markup=False, timeout=8)
        finally:
            self.is_busy = False
            self._tick()
