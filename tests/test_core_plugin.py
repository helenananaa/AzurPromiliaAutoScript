"""Shared host v1 contracts. The standalone install has no host dependency."""
from types import SimpleNamespace

import pytest

from apas.console import device_views
from apas.demo import sample_farm
from apas.observer import project
from apas.preferences import configure
from autoscript.agent.node import LocalAgent
from autoscript.hub import ConsoleHub, Snapshot


def test_shared_view_cannot_acquire_farm_authority():
    device, = device_views(["synthetic"], "unused")
    device.driver = SimpleNamespace(farm_actions=True)
    device.snapshot = lambda: Snapshot("running", "test", {"farm":project(sample_farm(1800000000))})
    hub = configure(ConsoleHub([device], shared=True))
    assert hub.mode == "readonly"
    assert not device.plan.guarded
    assert "预演" in device.plan.execute("AutoFarm").detail


def test_shared_editor_and_native_preview_use_one_store(tmp_path, monkeypatch):
    core = pytest.importorskip("autoscript_core")
    pytest.importorskip("autoscript_host.sdk")
    from apas.core_plugin import plugin
    from apas import joint
    from autoscript.files import ConsoleError

    assert plugin.id == "apas" and plugin.version_api == 1
    assert LocalAgent is core.LocalAgent
    device, = device_views(["synthetic"], "unused")
    device.snapshot = lambda: Snapshot("running", "test", {"farm":project(sample_farm(1800000000))})
    group = plugin.bind(None, ["apas-0"], [device], False, tmp_path)
    shared = group.instances["apas-0"]
    native = group.native_hub
    original = shared.settings()["revision"]
    assert original == native.config(0)["revision"]
    patch = [{"path":"AutoFarm.Strategy.Batch", "value":3}]
    shared.save(original, patch)
    current = native.config(0)["revision"]
    assert current != original
    with pytest.raises(ConsoleError):
        shared.save(original, patch)
    monkeypatch.setattr(joint, "solve_home", lambda farm, values: values["AutoFarm.Strategy.Batch"])
    assert native.preview(0, {"revision":current,"changes":[]}) == "3"
    assert native.preview(0, {"revision":current,"changes":[dict(patch[0], value="4")]}) == "4"
    assert current == shared.settings()["revision"]
    assert native.channels[0].settings.values["AutoFarm.Strategy.Batch"] == "3"
    assert not native.channels[0].plan.enabled
