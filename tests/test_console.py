"""Offline P0/P1 contract tests. Only synthetic state is used."""

import json
import subprocess
import sys
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from apas.console import device_views, parse_args
from apas.demo import sample_farm
from .home_fixtures import Clock, home
from apas.observer import from_file, project
from autoscript.files import ConsoleError
from autoscript.hub import ConsoleHub
from autoscript.server import create_app
from lab.vulkan_layer.test_farm import snapshot

HOST = "127.0.0.1:25560"
HEADERS = {"x-console-client": "1"}


def test_one_home_with_independent_log_cursors():
    hub = ConsoleHub([home()], demo=True)
    packet = hub.read(0)
    assert set(packet) == {"mode", "instances", "view"}
    assert len(packet["instances"]) == 1
    assert len(packet["view"]["payload"]["farm"]["plots"]) == 24
    cursor = packet["view"]["logs"]["cursor"]
    assert not hub.read(0, cursor)["view"]["logs"]["entries"]
    assert hub.read(0, -1)["view"]["logs"]["reset"]
    with pytest.raises(IndexError):
        hub.read(1)


def test_device_aliases_and_identity():
    a, b = device_views(["一号=localhost:1", "localhost:2"], "adb")
    assert a.label == "一号" and b.label == "设备 2"
    assert a.key != b.key
    with pytest.raises(ValueError):
        device_views(["一号=x", "二号=x"], "adb")
    with pytest.raises(ValueError):
        device_views(["一号=x", "一号=y"], "adb")
    with pytest.raises(ValueError):
        ConsoleHub([a, a])


@pytest.mark.parametrize(
    "field,value",
    [
        ("truncated", True),
        ("inHome", 0),
        ("hasBag", 0),
        ("sceneFields", 2),
        ("server", 0),
        ("schema", 2),
        ("buildings", []),
        ("bag", None),
    ],
)
def test_invalid_snapshot_is_not_an_empty_farm(field, value):
    with pytest.raises(ValueError):
        project({**sample_farm(1800000000), field: value})


def test_projection_whitelist_and_stack_order(tmp_path):
    farm = sample_farm(1800000000)
    farm["buildings"][-1]["queue"].append({"item": 310001, "quantity": 1, "secret": "private"})
    farm["buildings"][0]["crop"]["waterNum"] = {"secret": "private"}
    farm["bag"][0]["cropName"] = {"secret": "private"}
    path = tmp_path / "private.json"
    for source in [farm, {"farm": farm, "tmp_texts": ["private"], "pid": 999}]:
        path.write_text(json.dumps(source), encoding="utf8")
        packet = ConsoleHub([from_file(path)]).read(0)
        assert "nodes" not in packet and packet["mode"] == "readonly"
        assert "private" not in json.dumps(packet)
        data = packet["view"]["payload"]["farm"]
        assert data["plots"][0]["crop"]["water"][0] is None
        assert data["stock"][0]["name"] is None
        assert [r["item"] for r in data["queue"]] == [310001, 310002, 310001]
        assert "slot" not in json.dumps(data)


def test_live_observation_and_expiry():
    device = device_views(["演示=secret-device"], "adb")[0]
    clock = Clock()
    device._clock = clock
    hub = ConsoleHub([device])
    s = snapshot()
    with (
        patch("lab.vulkan_layer.farm.read_snapshot", return_value=s) as read,
        patch(
            "lab.vulkan_layer.farm.Reader.shell",
            side_effect=lambda self_cmd: (
                "42"
                if self_cmd.startswith("pidof")
                else "5.5 0.0\n42\ncom.manjuu.promilia/com.unity3d.player.UnityPlayerActivity"
            ),
        ),
        patch("lab.vulkan_layer.farm.Reader.tap") as tap,
    ):
        device.poll()
        packet = hub.read(0)
        assert packet["view"]["status"] == "running"
        assert packet["view"]["payload"]["generation"] == 20
        assert "secret-device" not in json.dumps(packet)
        hub.read(0)
        assert read.call_count == 1
        clock.now += device.ttl
        assert not hub.read(0)["view"]["payload"]
        device.poll()
        assert device.snapshot().status == "unknown"  # unchanged generation
        s["generation"] += 1
        device.poll()
        assert device.snapshot().status == "unknown"  # frame not advancing
        s["frame"] += 1
        s["monotonic_ms"] += 100
        device.poll()
        assert device.snapshot().status == "running"
        s["farm"]["inHome"] = 0
        device.poll()
        assert not device.snapshot().payload
        read.side_effect = OSError("private path")
        device.poll()
        assert device.snapshot().status == "error"
        assert "private" not in json.dumps(hub.read(0))
        tap.assert_not_called()


@pytest.mark.parametrize("args", [
    ["--demo"], ["--slots", "2"], ["--serial", "one", "--serial", "two"],
    ["--watch-mumu", "3", "--launch-game"], ["--watch-mumu", "3", "--manage"],
    ["--watch-mumu", "3", "--farm-actions"], ["--watch-mumu", "3", "--null-render"],
])
def test_standalone_rejects_demo_multi_device_and_watch_mutations(args):
    with pytest.raises(SystemExit) as exc:
        parse_args([*args, "--api-only"])
    assert exc.value.code == 2


def test_local_readonly_http_and_ws(tmp_path):
    instances = [home(), home(variant=1)]
    with pytest.raises(ConsoleError, match="单个 APAS"):
        create_app(ConsoleHub(instances), 25560, dist=None)
    app = create_app(ConsoleHub(instances[:1]), 25560, dist=None)
    with TestClient(app, base_url="http://" + HOST) as client:
        assert client.get("/api/bootstrap").status_code == 403
        assert (
            client.get(
                "/api/bootstrap", headers={**HEADERS, "origin": "https://example.com"}
            ).status_code
            == 403
        )
        assert (
            client.get("/api/bootstrap", headers={**HEADERS, "host": "example.com"}).status_code == 403
        )
        info = client.get("/api/bootstrap", headers=HEADERS).json()
        state = client.get("/api/state/0", headers=HEADERS)
        assert state.status_code == 200 and state.headers["cache-control"] == "no-store"
        assert client.get("/api/state/1", headers=HEADERS).status_code == 404
        assert client.get("/api/state/-1", headers=HEADERS).status_code == 404
        assert client.post("/api/action/0", headers=HEADERS).status_code in (404, 405)
        assert client.get("/api/settings/0", headers=HEADERS).status_code == 404
        ws = "ws://" + HOST + "/api/live/0"
        headers = {"origin": "http://" + HOST}
        with (
            pytest.raises(WebSocketDisconnect),
            client.websocket_connect(ws, headers=headers.copy(), subprotocols=["console.v1", "invalid"]),
        ):
            pass
        with client.websocket_connect(
            ws, headers=headers, subprotocols=["console.v1", info["session"]]
        ) as sock:
            assert sock.receive_json()["view"]["payload"] == state.json()["view"]["payload"]
            assert "view" not in sock.receive_json()


def test_standalone_without_core_or_an_embedded_agent():
    # Run a fresh interpreter even when pytest itself is hosted by Core.
    source = """
import importlib.util
import sys
from unittest.mock import patch

find = importlib.util.find_spec
def standalone(name, *args, **kwargs):
    if name.split(".")[0] in ("autoscript_core", "autoscript_host"):
        return None
    return find(name, *args, **kwargs)

sys.modules.update(autoscript_core=None, autoscript_host=None)
with patch.object(importlib.util, "find_spec", standalone):
    from apas import auto_farm, cli, console, mumu
    from apas.tui import app
    from tests.home_fixtures import Clock, home
    clock = Clock()
    hub = console.configure(console.ConsoleHub([home(clock)], demo=True), clock=clock)
    hub.channels[0].plan.tick()
    assert hub.read(0)["view"]["schedule"]["history"]
    assert not any(".agent." in name and name.startswith("autoscript.") for name in sys.modules)
"""
    subprocess.run([sys.executable, "-B", "-c", source], check=True, timeout=30)
