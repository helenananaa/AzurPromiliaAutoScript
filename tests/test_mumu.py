"""No external programs or devices. Exercise the real host, session guard and command vectors."""

import json
import time
from pathlib import Path
from unittest.mock import call, patch

import pytest

from apas.mumu import MuMuDriver, SessionGuard, reconcile, restore_pending, running
from apas.mumu_backend import (
    Machine,
    MuMuBackend,
    Process,
    manager_info,
    world_complete,
)
from apas.preferences import configure
from autoscript.attached_adb import AttachedAdb
from autoscript.files import ConsoleError, fingerprint
from autoscript.hub import ConsoleHub
from autoscript.runtime_command import RuntimeCommandResult
from lab.vulkan_layer.farm import ACTIVITY, PACKAGE
from lab.vulkan_layer.test_farm import snapshot


def saved_token(driver):
    return json.loads(SessionGuard(driver).path.read_text("utf8"))["records"][driver.instance.key]["token"]


def logs():
    lines = Path("lab/vulkan_layer/null-results-20261220/cold-scene.txt").read_text("utf8").splitlines()
    return [
        f"10000{i}.000000 44 100 I Unity   : " + row.partition("Unity   : ")[2]
        for i, row in enumerate(lines)
    ]


def test_ordered_scene_proof():
    a, b, c = logs()
    text = f"{a}\n{b}\n{c}"
    assert world_complete(text, 44, 0, 10**12)
    assert not world_complete(text, 45, 0, 10**12)
    assert not world_complete(text, 44, 100000000000, 10**12)
    for rows in ((a, b), (a, c), (b, c), (a, c, b), (a, b, c, a)):
        assert not world_complete("\n".join(rows), 44, 0, 10**12)


class Emulator(MuMuBackend):
    """A manager and ADB double. Real lifecycle code runs above this boundary."""

    def __init__(self, root, *, on=False):
        self.manager = root / "MuMuManager.exe"
        self.vm = Machine(3, 1, 16480, root)
        self.ref = self.game_pid = self.game_ticks = self.boundary = None
        self.owned = self.attempted = False
        self.on = on
        self.pid = 51
        self.born = time.time() - 10
        self.game_running = False
        self.commands = []
        self.fail_command = None
        self.now = 0
        self.alien = False
        AttachedAdb.__init__(
            self,
            self,
            "adb",
            self.vm.serial,
            PACKAGE,
            ACTIVITY,
            monotonic=lambda: self.now,
            sleep=self.advance,
        )

    def advance(self, delay):
        self.now += delay

    def info(self):
        return manager_info(self, self.manager, 3)

    def run(self, spec):
        self.commands.append(spec)
        code = 0
        out = ""
        label = spec.label
        if label == "mumu-info":
            out = json.dumps(
                {
                    "index": "3",
                    "created_timestamp": 1,
                    "android_version": "15.0",
                    "is_android_started": self.on,
                    "is_process_started": self.on,
                    "error_code": 0,
                    "pid": self.pid if self.on else 0,
                    "adb_port": self.vm.port,
                    "adb_host_ip": "127.0.0.1",
                }
            )
        elif label in ("mumu-launch", "mumu-shutdown"):
            assert spec.mutating and spec.argv[1:] == ("control", "-v", "3", label.split("-")[1])
            self.on = label == "mumu-launch"
            self.born = time.time()
            out = '{"errcode":0}'
        elif label == "adb-connect":
            assert spec.mutating and spec.argv[-2:] == ("connect", self.serial)
        elif label == "adb-devices":
            out = "List of devices attached\nother\tdevice\n" + self.serial + "\tdevice"
        else:
            assert spec.argv[:5] == ("adb", "-P", "5037", "-s", self.serial)
            values = {
                "adb-get-state": "device",
                "android-boot-completed": "1",
                "android-package-manager": "package:/system/android.apk",
                "game-path": "package:/game.apk",
                "device-time": "1000050000.000000",
                "clock-ticks": "100",
                "guest-uptime": "300 100",
                "game-foreground": "topResumedActivity=ActivityRecord{u0 " + ACTIVITY + " t2}",
                "game-pid": "44",
                "game-start-ticks": "44 (game) " + " ".join(["S"] + ["0"] * 18 + ["1000"]),
                "world-flow": "\n".join(s.replace("10000", "100004999") for s in logs()),
            }
            if label in ("game-before", "game-pid"):
                code, out = (0, "44") if self.game_running else (1, "")
            elif label == "game-launch":
                assert spec.mutating and spec.argv[-5:] == (
                    "--es",
                    "unity",
                    "-force-gfx-st",
                    "-n",
                    ACTIVITY,
                )
                self.game_running = True
                out = "Status: ok"
            else:
                out = values[label]
        failed = label == self.fail_command
        return RuntimeCommandResult(label, -1 if failed else code, out, "", 123, timed_out=failed)

    def mutations(self):
        return [s.label for s in self.commands if s.mutating]


@pytest.fixture
def vm(tmp_path, monkeypatch):
    device = Emulator(tmp_path)
    monkeypatch.setattr(
        "apas.mumu_backend.process_identity", lambda *_: Process(device.pid, device.born)
    )
    monkeypatch.setattr(
        "apas.mumu_backend.listeners",
        lambda _: (
            {(99 if device.alien else device.pid, "127.0.0.1")} if device.on or device.alien else set()
        ),
    )
    monkeypatch.setattr(
        "apas.mumu_backend.psutil.pid_exists", lambda pid: device.on and pid == device.pid
    )
    return device


def test_watch_home_waits_without_launch_or_task_failures(vm, monkeypatch):
    from apas.mumu import watch_home

    vm.on = True
    monkeypatch.setattr("apas.mumu.MuMuBackend", lambda *_: vm)
    monitor = watch_home(3, "unused", "unused")
    hub = configure(ConsoleHub([monitor]))
    hub.config(0, {"revision": monitor.plan.store.revision,
                   "changes": [{"path": "Plan.Scheduler.Enable", "value": True}]})
    with patch.object(monitor, "read_sample", return_value=snapshot()) as read:
        with patch.object(monitor._stop, "wait", side_effect=lambda _: monitor._stop.set()):
            monitor._run()
        assert not monitor.plan.history and monitor.snapshot().status == "idle"
        assert "游戏未运行" in monitor.snapshot().detail
        read.assert_not_called()
        vm.game_running = True
        monitor.poll()
        assert monitor.snapshot().payload["farm"]
        vm.alien = True
        monitor.poll()
        assert monitor.snapshot().status == "error" and not monitor.snapshot().payload
        read.assert_called_once()
    assert not vm.mutations()


def test_managed_single_cycle_and_receipt(tmp_path, vm):
    driver = MuMuDriver(vm, tmp_path, manage=True, once=True)
    with running(driver, None) as hub:
        assert driver.finished.wait(3)
        assert hub.read(0)["view"]["payload"]["runtime"]["phase"] == "stopped"
        assert driver.safe and driver.ready and not driver.failure
        with pytest.raises(ConsoleError):
            driver.verify_release("wrong")
    assert vm.mutations() == ["mumu-launch", "adb-connect", "game-launch", "mumu-shutdown"]
    proof = json.loads((tmp_path / "mumu-3.receipt.json").read_text("utf8"))
    assert proof["released"] and proof["token"] == driver.token
    assert vm.serial not in json.dumps(proof)
    assert not saved_token(driver)


@pytest.mark.parametrize("goal", ["android", "foreground", "world"])
def test_attach_never_stops_external_device(tmp_path, vm, goal):
    vm.on = vm.game_running = True
    driver = MuMuDriver(vm, tmp_path, goal=goal, once=True)
    with running(driver, None):
        assert driver.finished.wait(3)
    assert vm.on and driver.ready and driver.safe and not driver.failure
    assert vm.mutations() == ["adb-connect"]


def test_no_implicit_launch_or_adoption(tmp_path, vm):
    vm.on = True
    driver = MuMuDriver(vm, tmp_path, manage=True, once=True)
    with running(driver, None):
        assert driver.finished.wait(3)
    assert vm.on and driver.failure and not vm.mutations()
    driver = MuMuDriver(vm, tmp_path, once=True)
    with running(driver, None):
        assert driver.finished.wait(3)
    assert vm.on and driver.failure and vm.mutations() == ["adb-connect"]


def test_manual_launch_permission(tmp_path, vm):
    vm.on = True
    driver = MuMuDriver(vm, tmp_path, launch=True, once=True)
    with running(driver, None):
        assert driver.finished.wait(3)
    assert vm.on and driver.ready and vm.mutations() == ["adb-connect", "game-launch"]


@pytest.mark.parametrize("change", ["pid", "timestamp", "listener"])
def test_unknown_identity_keeps_session(tmp_path, vm, change):
    driver = MuMuDriver(vm, tmp_path, goal="android", manage=True)
    with pytest.raises(ConsoleError, match="未确认"), running(driver, None):
        for _ in range(100):
            if driver.ready:
                break
            time.sleep(0.01)
        assert driver.ready
        if change == "pid":
            vm.pid += 1
        if change == "timestamp":
            vm.born += 1
        if change == "listener":
            vm.alien = True
    assert "mumu-shutdown" not in vm.mutations()
    new = MuMuDriver(vm, tmp_path, manage=True)
    with pytest.raises(ConsoleError, match="上一次"), running(new, None):
        pytest.fail("unsafe relaunch")
    with pytest.raises(ConsoleError):
        reconcile(new)
    vm.alien = vm.on = False
    reconcile(new)
    assert not saved_token(new)


def test_ambiguous_launch_never_retries(tmp_path, vm):
    vm.fail_command = "mumu-launch"
    driver = MuMuDriver(vm, tmp_path, manage=True, once=True)
    with pytest.raises(ConsoleError), running(driver, None):
        assert driver.finished.wait(3)
    assert vm.mutations() == ["mumu-launch"] and not driver.safe


def test_game_failure_cleans_only_owned_vm(tmp_path, vm):
    vm.fail_command = "game-launch"
    driver = MuMuDriver(vm, tmp_path, manage=True, once=True)
    with running(driver, None):
        assert driver.finished.wait(3)
    assert not vm.on and driver.failure and driver.safe and not driver.ready
    assert vm.mutations().count("game-launch") == 1


def test_manager_rejects_ambiguous_flags(vm):
    for index in (True, -1, "all", "3,4"):
        with pytest.raises(ConsoleError):
            manager_info(vm, vm.manager, index)
    assert not vm.commands


def test_only_one_supervisor(tmp_path, vm):
    driver = MuMuDriver(vm, tmp_path, goal="android", manage=True)
    with running(driver, None), pytest.raises(ConsoleError), running(MuMuDriver(vm, tmp_path), None):
        pytest.fail("double claim")
    assert not vm.on


@pytest.mark.parametrize("null_render", [False, True])
def test_home_waits_for_two_samples_then_finishes_plan(tmp_path, vm, null_render):
    driver = MuMuDriver(vm, tmp_path, goal="home", manage=True, once=True, null_render=null_render)
    view = driver.instance
    directory = tmp_path / "preferences"
    configure(ConsoleHub([view]), directory)
    view.plan.store.save(view.plan.store.revision, [{"path": "Plan.Scheduler.Enable", "value": True}])
    samples = []
    for i in range(6):
        row = snapshot()
        row.update(pid=44, generation=20 + i, frame=100 + i, monotonic_ms=5000 + i * 50)
        row["thread_name"] = "UnityMain"
        row["render"]["fps_limit"] = 12
        samples.append(row)

    def world(observer, timeout):
        observer.last = {**samples[0], "farm": {"inHome": 0}}

    with (
        patch("apas.mumu.verify"),
        patch("apas.mumu.NullEnvironment") as env,
        patch("apas.mumu.NullObserver.progress") as progress,
        patch("apas.mumu.enter_world", side_effect=world) as enter,
        patch("apas.mumu.navigate_home") as navigate,
        patch("lab.vulkan_layer.farm.Reader.tap") as tap,
        patch(
            "lab.vulkan_layer.farm.Reader.shell",
            side_effect=lambda cmd: "44" if cmd.startswith("pidof") else "5.5 0\n44\n" + ACTIVITY,
        ),
        patch("lab.vulkan_layer.farm.read_snapshot", side_effect=samples) as read,
        patch.object(driver, "_sleep", return_value=None),
    ):
        env.return_value.prepare.side_effect = lambda **_: vm.game(True, 60, require_cold=True)
        with running(driver, directory) as hub:
            assert driver.finished.wait(3)
            data = hub.read(0)["view"]
            assert driver.safe and driver.ready and not driver.failure
            assert [r["name"] for r in data["schedule"]["history"]] == ["HomeCheck"]
            assert read.call_count == 2
            assert "farm" not in data["payload"]
            tap.assert_not_called()
        if null_render:
            assert driver.restored and driver.observer.summary()["generation"] == 21
            progress.assert_called_once_with(driver.timeout)
            enter.assert_called_once_with(driver.observer, driver.timeout)
            assert navigate.call_args_list == [
                call(driver.observer, driver.timeout),
                call(driver.observer, 35, leave=True),
            ]
        else:
            env.assert_not_called()
            enter.assert_not_called()
            navigate.assert_not_called()
    assert not vm.on


def test_receipt_replacement_cannot_clear_session(tmp_path, vm):
    vm.on = True
    driver = MuMuDriver(vm, tmp_path, goal="android", once=True)
    with pytest.raises(ConsoleError, match="未确认"), running(driver, None):
        assert driver.finished.wait(3)
        path = tmp_path / "mumu-3.receipt.json"
        proof = json.loads(path.read_text("utf8"))
        proof["token"] = "a-different-run"
        path.write_text(json.dumps(proof), encoding="utf8")
    assert saved_token(driver)
    assert vm.on and "mumu-shutdown" not in vm.mutations()


def test_foreground_is_not_home_or_world(tmp_path, vm):
    vm.game_running = vm.on = True
    driver = MuMuDriver(vm, tmp_path, goal="world", once=True, timeout=5)
    with (
        patch.object(vm, "world", return_value=False),
        patch.object(driver, "_sleep", side_effect=[None, None, ConsoleError("等待世界超时")]),
        running(driver, None),
    ):
        assert driver.finished.wait(3)
        assert not driver.ready and driver.failure == "等待世界超时"
        assert driver.safe and vm.on


def test_restart_does_not_reconcile_different_generation(tmp_path, vm):
    driver = MuMuDriver(vm, tmp_path, manage=True, once=True)
    vm.fail_command = "mumu-launch"
    with pytest.raises(ConsoleError), running(driver, None):
        assert driver.finished.wait(3)
    vm.vm = Machine(3, 2, vm.vm.port, tmp_path)
    other = MuMuDriver(vm, tmp_path, manage=True, once=True)
    with pytest.raises(ConsoleError), SessionGuard(other).own():
        pytest.fail("different instance must not adopt stale reservations")
    assert vm.mutations() == ["mumu-launch"]


def test_managed_binding_checks_static_port(tmp_path):
    from apas.mumu_backend import load_machine

    path = tmp_path / "vms" / "MuMuPlayer-15.0-3" / "configs"
    path.mkdir(parents=True)

    def attempt(port):
        (path / "vm_config.json").write_text(
            json.dumps({"vm": {"nat": {"port_forward": {"adb": {"host_port": port}}}}}), encoding="utf8"
        )
        return load_machine(tmp_path / "nx_main" / "MuMuManager.exe", 3, {"created_timestamp": 1})

    assert attempt("16480").serial == "127.0.0.1:16480"
    for port in ("5037", 1, True, "16480;other", 65536, "localhost:10000"):
        with pytest.raises(ConsoleError):
            attempt(port)


@pytest.mark.parametrize("failed", ["", "sampling", "cleanup"])
def test_null_lifecycle_and_reservation(vm, tmp_path, failed):
    driver = MuMuDriver(vm, tmp_path, manage=True, null_render=True, once=True)
    with (
        patch("apas.mumu.verify"),
        patch("apas.mumu.NullEnvironment") as environment,
        patch("apas.mumu.NullObserver") as observer,
    ):
        env = environment.return_value
        obs = observer.return_value
        obs.summary.return_value = None
        if failed == "sampling":
            obs.progress.side_effect = ConsoleError("sampling")
        if failed == "cleanup":
            env.restore.side_effect = ConsoleError("cleanup")
            with pytest.raises(ConsoleError), running(driver, None):
                assert driver.finished.wait(3)
            assert not driver.safe and not driver.restored and vm.on
            assert saved_token(driver) == driver.token
            driver.recovery_path.write_text("{}", encoding="utf8")
            new = MuMuDriver(vm, tmp_path, once=True)
            with pytest.raises(ConsoleError, match="restore-null"), running(new, None):
                pytest.fail("unresolved environment must block normal operation")
            with pytest.raises(ConsoleError, match="cleanup"):
                restore_pending(new)
            env.restore.side_effect = driver.recovery_path.unlink
            restore_pending(new)
            environment.assert_called_with(vm, tmp_path, new.binding, driver.token)
            assert not saved_token(new)
            assert vm.on and "mumu-shutdown" not in vm.mutations()
        else:
            with running(driver, None):
                assert driver.finished.wait(3)
            assert driver.ready == (not failed) and driver.safe and driver.restored and not vm.on
            assert driver.failure == failed
        env.prepare.assert_called_once_with(restart=False, restore_game=False, fps=12)
        assert env.activated.called == (failed != "sampling")
        assert env.restore.call_count == (3 if failed == "cleanup" else 1)


@pytest.mark.parametrize(
    "options",
    [
        {"restart_game": True},
        {"null_render": True, "goal": "android"},
        {"null_render": True, "fps": 31},
        {"null_render": True, "launch": True},
        {"fps": 10},
    ],
)
def test_invalid_render_options(vm, tmp_path, options):
    with pytest.raises(ConsoleError):
        MuMuDriver(vm, tmp_path, **options)
    assert not vm.commands


def test_old_session_requires_verified_recovery(tmp_path, vm):
    driver = MuMuDriver(vm, tmp_path, manage=True, once=True)
    key = "mumu-3"
    resources = {"account:apas/mumu-3", "mumu:3", "adb:" + vm.vm.serial}
    record = {
        "schema": "alas-headless.node-state/v1",
        "node": key,
        "claims": sorted(fingerprint(r) for r in resources),
        "identities": {key: fingerprint(sorted(resources) + ["apas", driver.binding])},
        "records": {key: {"phase": "busy", "token": "b" * 32, "started": 1800000000,
                          "since": 1800000000, "revision": "old"}},
    }
    path = tmp_path / "node-mumu-3.json"
    path.write_text(json.dumps(dict(record, checksum=fingerprint(record))), encoding="utf8")
    with pytest.raises(ConsoleError, match="上一次"), running(driver, None):
        pytest.fail("unverified legacy session was adopted")
    assert not vm.commands
    reconcile(driver)
    assert not saved_token(driver)
    with running(driver, None):
        assert driver.finished.wait(3)
        assert driver.safe and driver.token != "b" * 32
    assert not saved_token(driver)


def test_no_boot_before_reservation_is_durable(tmp_path, vm):
    driver = MuMuDriver(vm, tmp_path, manage=True, once=True)
    with patch("apas.lifecycle.atomic_json", side_effect=OSError), pytest.raises(OSError), running(driver, None):
        pytest.fail("started without a durable reservation")
    assert not vm.commands and driver.worker is None


def test_corrupt_session_fails_closed(tmp_path, vm):
    driver = MuMuDriver(vm, tmp_path, manage=True, once=True)
    path = SessionGuard(driver).path
    path.write_text('{"checksum":"invalid"}', encoding="utf8")
    with pytest.raises(ConsoleError, match="损坏"), running(driver, None):
        pytest.fail("corrupt reservation was overwritten")
    assert not vm.commands and path.read_text("utf8") == '{"checksum":"invalid"}'


def test_abandoned_session_blocks_same_port_on_different_index(tmp_path, vm):
    driver = MuMuDriver(vm, tmp_path, manage=True, once=True)
    with SessionGuard(driver).own() as guard:
        guard.reserve("a" * 32)
    vm.vm = Machine(4, 1, vm.vm.port, tmp_path)
    with pytest.raises(ConsoleError, match="端口"), running(MuMuDriver(vm, tmp_path), None):
        pytest.fail("reused unresolved resource")
    assert not vm.commands
