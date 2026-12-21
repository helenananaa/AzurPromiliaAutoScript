"""Shared adapter tests with the APAS command double. No actual device."""

import copy
import json
import time

import pytest
from apas.mumu import MuMuDriver, make_node
from apas.shared import ManagedSlot, factory_for
from .test_mumu import vm as vm  # noqa: PLC0414

from autoscript.agent.model import AgentError, Policy, Profile
from autoscript.agent.state import Journal
from autoscript.agent.node import LocalAgent
from autoscript.agent.demo import Clock, ExampleGame


def setup_slot(vm, tmp_path):
    def build():
        # Each supervisor gets its own process reference, talking to the same fake manager.
        backend = copy.copy(vm)
        backend.run = vm.run
        return MuMuDriver(backend, tmp_path / "mumu", manage=True, goal="foreground")

    slot = ManagedSlot(build, None)
    clock = Clock()
    other = ExampleGame("other", clock, duration=5, period=180)
    policy = Policy(slots=1, min_session=0, max_session=10, prewarm=5, idle_release=30)
    node = LocalAgent(
        Journal(tmp_path / "node", "desktop"),
        policy,
        [
            (Profile("mumu-3", "apas", "one", "queued", 70, True), slot),
            (Profile("ship", "alas", "two", "queued", 40, True), other),
        ],
        clock=clock,
    )
    return node, slot, other


def ready(slot):
    deadline = time.monotonic() + 4
    while not slot.driver.ready and not slot.driver.finished.is_set() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert slot.driver.ready, slot.driver.failure


def test_repeat_after_verified_exit_and_native_lock(vm, tmp_path):
    node, slot, other = setup_slot(vm, tmp_path)
    with node.open():
        try:
            node.tick()
            ready(slot)
            first = slot.driver
            assert first.worker.is_alive()
            assert not other.starts
            with pytest.raises(AgentError), make_node(first).open():
                pytest.fail("duplicated by standalone supervisor")
            assert slot.legacy.journal.read()["records"]["mumu-3"]["token"] == first.token
            node.clock.now += 11
            node.tick()
            assert first.finished.wait(4)
            first.worker.join(2)
            assert not other.starts and not vm.on
            node.tick()
            assert other.starts and not slot.legacy.journal.read()["records"]["mumu-3"]["token"]
            node.clock.now += 6
            node.tick()
            node.clock.now += 3
            vm.game_running = False
            node.tick()
            ready(slot)
            assert slot.driver is not first and slot.driver.token != first.token
            assert slot.driver.backend is not first.backend
            assert node.used == 1
            node.pause("mumu-3")
            assert slot.driver.finished.wait(4)
            slot.driver.worker.join(2)
            node.tick()
            assert node.used == 0 and not vm.on
            assert vm.mutations().count("mumu-launch") == vm.mutations().count("mumu-shutdown") == 2
        finally:
            slot.driver.cancel.set()
            if slot.driver.worker:
                slot.driver.worker.join(5)


def test_no_handoff_after_receipt_replacement(vm, tmp_path):
    node, slot, other = setup_slot(vm, tmp_path)
    with node.open():
        node.tick()
        try:
            ready(slot)
        finally:
            node.pause("mumu-3")
            slot.driver.worker.join(5)
        proof = tmp_path / "mumu/mumu-3.receipt.json"
        data = json.loads(proof.read_text(encoding="utf8"))
        data["token"] = "another-generation"
        proof.write_text(json.dumps(data), encoding="utf8")
        node.tick()
        assert node.used == 1 and not other.starts and node.records["mumu-3"].phase == "blocked"
        assert slot.legacy.journal.read()["records"]["mumu-3"]["token"] == slot.driver.token


def test_foreign_vm_cannot_be_started_or_stopped(vm, tmp_path):
    node, _, _ = setup_slot(vm, tmp_path)
    vm.on = True
    with node.open():
        node.tick()
        assert node.records["mumu-3"].phase == "failed"
        assert vm.on and not vm.mutations()


def test_profile_cannot_grant_vm_authority():
    factory = factory_for(
        set(), manager="unused", adb="unused", settings_dir=None, null_render=False, timeout=20
    )
    with pytest.raises(AgentError, match="命令行"):
        factory(Profile("mumu-3", "apas", "p"), {"index": 3}, None)
    with pytest.raises(AgentError):
        factory(Profile("mumu-3", "apas", "p"), {"index": 3, "manage": True}, None)
