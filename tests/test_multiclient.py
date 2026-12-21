"""P2. Synthetic instances only, real local transport and Textual pilot."""

import asyncio
import json
import socket
import threading
import time
from contextlib import ExitStack

import pytest
import uvicorn
from fastapi.testclient import TestClient

from apas.cli import main
from apas.console import device_views
from .home_fixtures import mixed
from apas.preferences import configure
from apas.tui.app import ConsoleTUI
from apas.tui.widgets.config_modal import ConfigModal
from autoscript.agent.runtime import background
from autoscript.client import Client
from autoscript.files import ConsoleError
from autoscript.hub import ConsoleHub
from autoscript.server import create_app

SHOW = "Home.Fields.ShowEmpty"
LOW = "Home.Inventory.Low"
ORDER = "Home.Inventory.Order"
INTERVAL = "Home.Observer.Interval"


def edit(path, value):
    return {"path": path, "value": value}


def commit(hub, index, revision, *items):
    return hub.config(index, {"revision": revision, "changes": list(items)})


def demo(tmp_path):
    instances, _ = mixed(tmp_path)
    return configure(ConsoleHub(instances, demo=True), tmp_path / "settings")


def test_instance_settings_persistence_and_conflict(tmp_path):
    hub = demo(tmp_path)
    old = hub.config(0)["revision"]
    other = hub.config(1)["revision"]
    packet = hub.read(0)
    commit(hub, 0, old, edit(SHOW, False), edit(LOW, "5"), edit(ORDER, "few"))
    after = hub.read(0)
    assert after["view"]["revision"] != packet["view"]["revision"]
    assert after["view"]["config_revision"] != old
    assert after["view"]["logs"]["entries"][-1]["text"] == "观测设置已保存"
    assert hub.config(1)["revision"] == other
    with pytest.raises(ConsoleError):
        commit(hub, 0, old, edit(SHOW, True))
    with pytest.raises(ConsoleError):
        commit(hub, 0, other, edit(SHOW, True))
    with pytest.raises(IndexError):
        hub.config(2)
    reopened = demo(tmp_path)
    data = reopened.read(0)["view"]["payload"]["farm"]
    assert not data["show_empty"] and data["stock"][0]["low"] and data["stock"][0]["quantity"] == 3
    assert reopened.read(1)["view"]["payload"]["farm"]["show_empty"]
    commit(reopened, 0, reopened.config(0)["revision"], edit(SHOW, True))
    with pytest.raises(ConsoleError):
        commit(hub, 0, hub.config(0)["revision"], edit(LOW, "10"))
    assert not hub.read(0)["view"]["payload"]["farm"]["show_empty"]


@pytest.mark.parametrize(
    "invalid",
    [
        edit(SHOW, True),
        edit(LOW, 5),
        edit(ORDER, "other"),
        edit(INTERVAL, "3"),
        edit("Home.Game.Buy", True),
    ],
)
def test_validation_is_atomic(tmp_path, invalid):
    hub = demo(tmp_path)
    before = hub.config(0)
    with pytest.raises(ConsoleError):
        commit(hub, 0, before["revision"], edit(SHOW, False), invalid)
    assert before == hub.config(0)
    assert not (tmp_path / "settings").exists()


def test_device_binding_and_config_storage(tmp_path):
    a, b = device_views(["A=private-one", "B=private-two"], "adb")
    hub = configure(ConsoleHub([a, b]), tmp_path)
    commit(hub, 0, hub.config(0)["revision"], edit(INTERVAL, "5"))
    assert a.interval() == 5 and b.interval() == 2
    b2, a2 = device_views(["b=private-two", "a=private-one"], "adb")
    configure(ConsoleHub([b2, a2]), tmp_path)
    assert a2.interval() == 5 and b2.interval() == 2
    (file,) = tmp_path.glob("*.json")
    assert "private" not in file.read_text("utf8") and "private" not in json.dumps(hub.read(0))
    file.write_text('{"schema":1,"schema":2}', encoding="utf8")
    with pytest.raises(ConsoleError):
        configure(ConsoleHub([a]), tmp_path)


def test_api_save_guard(tmp_path):
    instances, _ = mixed(tmp_path, single=True)
    hub = configure(ConsoleHub(instances, demo=True), tmp_path / "settings")
    headers = {"x-console-client": "1"}
    with TestClient(
        create_app(hub, 25560, dist=None), base_url="http://127.0.0.1:25560", headers=headers
    ) as client:
        url = "/api/settings/0"
        revision = client.get(url).json()["revision"]
        command = {
            "action": "save",
            "confirmed": True,
            "changes": [edit(SHOW, False)],
            "revision": revision,
        }
        assert client.post(url, json=command).status_code == 403
        client.headers["x-console-session"] = client.get("/api/bootstrap").json()["session"]
        for malformed in [
            {"action": "start"},
            {"confirmed": 1},
            {"file": "ignored"},
            {"changes": [edit(SHOW, 1)]},
        ]:
            assert client.post(url, json=command | malformed).status_code == 422
        assert client.post(url, json={**command, "revision": "x" * 18000}).status_code == 413
        assert client.post(url, json=command).status_code == 200
        assert client.post(url, json=command).status_code == 409
        assert client.post("/api/action/0", json=command).status_code == 404


@pytest.fixture
def port(tmp_path):
    with ExitStack() as stack:
        sock = stack.enter_context(socket.socket())
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        instances, node = mixed(tmp_path, single=True)
        hub = configure(ConsoleHub(instances, node=node, demo=True))
        stack.enter_context(background(node, demo=True))
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(hub, port, dist=None),
                ws="websockets-sansio",
                proxy_headers=False,
                access_log=False,
                log_level="warning",
            )
        )
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started
            yield port
        finally:
            server.should_exit = True
            thread.join(5)
            assert not thread.is_alive()


def test_cli(port, capsys):
    def run(*args):
        return main(["--connect", str(port), *args])

    for cmd in ["status", "tasks", "logs", "stock", "farm", "settings"]:
        assert run(cmd, "--json") == 0
        assert json.loads(capsys.readouterr().out)
    client = Client(port).connect()
    revision = client.document(0).revision
    assert run("set", SHOW + "=false") == 1
    assert run("set", SHOW + "=false", "--yes", "--revision", revision) == 0
    assert run("set", SHOW + "=true", "--yes", "--revision", revision) == 1
    assert not client.state(0)["view"]["payload"]["farm"]["show_empty"]
    with pytest.raises(SystemExit):
        run("stock", "-i", "3")
    with pytest.raises(SystemExit):
        run("queue")


def test_garden_settings_shared_by_tui_and_api(port):
    from textual.widgets import Input, Select

    async def run():
        client = Client(port).connect()
        app = ConsoleTUI(client)
        async with app.run_test(size=(110, 35)) as pilot:
            await pilot.pause(.5)
            await pilot.press("t", "f")
            await pilot.pause(.5)
            assert app.screen.current_task == "AutoFarm"
            app.screen.query_one("#field_AutoFarm_Strategy_Seed", Select).value = "310006"
            app.screen.query_one("#field_AutoFarm_Strategy_Reserve", Input).value = "8"
            app.screen.query_one("#field_AutoFarm_Strategy_Batch", Input).value = "13"
            await pilot.press("ctrl+s")
            assert isinstance(app.screen, ConfigModal)
            app.screen.query_one("#field_AutoFarm_Strategy_Batch", Input).value = "3"
            await pilot.press("ctrl+s", "y")
            await pilot.pause(.5)
            fields = {f["arg"]: f["value"] for g in client.document(0).groups("AutoFarm") for f in g["items"]}
            assert (fields["Seed"], fields["Batch"], fields["Reserve"]) == ("310006", "3", "8")
            await pilot.press("t", "p")
            await pilot.pause(.5)
            assert app.screen.current_task == "HomeProduction"
            await pilot.press("escape", "q")
    asyncio.run(run())


def test_tui(port):
    from textual.widgets import DataTable, Select, Switch

    async def run():
        client = Client(port).connect()
        app = ConsoleTUI(client)
        async with app.run_test(size=(114, 34)) as pilot:
            await pilot.pause(0.4)
            assert app.query_one(DataTable).row_count == 24
            await pilot.press("t")
            await pilot.pause(0.15)
            assert "任务计划" in app.screen.heading
            await pilot.press("escape", "2")
            await pilot.pause(0.3)
            assert app.query_one(DataTable).row_count == 24
            assert not app.query_one("#btn-history").display
            assert not app.query_one("#instance-list").display
            await pilot.press("b", "escape", "h", "1")
            await pilot.pause(0.4)
            await pilot.press("e")
            await pilot.pause(0.4)
            assert isinstance(app.screen, ConfigModal)
            assert app.screen.query_one(Switch).value
            await pilot.click(Switch)
            await pilot.press("ctrl+s", "y")
            await pilot.pause(0.5)
            assert not client.state(0)["view"]["payload"]["farm"]["show_empty"]
            assert app.query_one(DataTable).row_count == 18
            await pilot.resize_terminal(65, 21)
            await pilot.press("enter")
            await pilot.pause(0.3)
            assert not app.screen.query_one(Switch).value
            app.screen.query_one("#select-task", Select).value = "Plan"
            await pilot.pause(0.3)
            assert app.screen.query_one(Switch).value
            await pilot.click(Switch)
            await pilot.press("ctrl+s", "y")
            await pilot.pause(0.5)
            assert not client.state(0)["view"]["schedule"]["enabled"]
            with pytest.raises(ConsoleError):
                client.state(1)
            await pilot.press("3")
            await pilot.pause(0.3)
            assert app.index == 0 and app.packet["view"]["game"] == "apas"
            assert not isinstance(app.screen, ConfigModal)
            await pilot.press("q")

    asyncio.run(run())
