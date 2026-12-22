# SPDX-License-Identifier: GPL-3.0-only
# Adapted 2026-12-20 from wess09/AzurPilot @ c8ddc0c6f06b55f054742f5deb782e45a4aec0ea.
# See webui/UPSTREAM.md for source paths and changes.
"""Single-session actions for the APAS terminal."""

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import ScrollableContainer
from textual.message import Message
from textual.widgets import Button, Label

ACTION_BUTTON_IDS = ("btn-config", "btn-refresh", "btn-stock")


class Sidebar(ScrollableContainer):
    """侧边栏面板。"""

    DEFAULT_CSS = """
    Sidebar {
        width: 24;
        dock: left;
        background: $panel;
        border-right: solid $primary-darken-2;
        padding: 0 1;
        overflow-y: auto;
        scrollbar-size-vertical: 1;
    }
    #actions-title {
        text-style: bold;
        color: $accent;
        margin-top: 1;
        margin-bottom: 0;
    }
    .action-btn {
        width: 100%;
        margin-bottom: 0;
    }
    #hint-label {
        color: $text-muted;
        margin-top: 1;
        text-align: center;
        text-wrap: wrap;
        height: auto;
    }
    """

    class ActionTriggered(Message):
        """控制操作事件。"""

        def __init__(self, action: str) -> None:
            super().__init__()
            self.action = action

    def compose(self) -> ComposeResult:
        yield Label("管理", id="actions-title")
        # Text 不会被当作 Rich markup 解析，方括号提示才能原样显示。
        yield Button(Text("观测设置 [C]"), id="btn-config", variant="primary", classes="action-btn")
        yield Button(Text("种子库存 [B]"), id="btn-stock", classes="action-btn")
        yield Button(Text("刷新状态 [R]"), id="btn-refresh", variant="default", classes="action-btn")
        yield Label(
            "Q 退出界面\n服务继续运行",
            id="hint-label",
            markup=False,
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """按钮点击事件处理。"""
        btn_id = event.button.id
        if btn_id in ACTION_BUTTON_IDS:
            self.post_message(self.ActionTriggered(btn_id.removeprefix("btn-")))
