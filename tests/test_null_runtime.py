"""Synthetic ADB and observer, no Android device required."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from apas import null_navigation as nav
from apas.null_build import DIGEST, verify
from apas.null_observer import advanced, validate
from apas.null_runtime import FPS, LAYER, ROUTE, NullEnvironment
from autoscript.files import ConsoleError
from lab.vulkan_layer.test_farm import snapshot, text


class Guest:
    def __init__(self):
        self.vm = SimpleNamespace(index=3)
        self.user = "2000"
        self.props = {FPS: "", ROUTE: ""}
        self.files = {}
        self.pid = 90
        self.game_pid = None
        self.game_ticks = None
        self.fail = None
        self.calls = []
        self.valid = True

    def verify(self):
        if not self.valid:
            raise ConsoleError("foreign")

    def _connect_adb_transport(self):
        pass

    def foreground(self):
        return self.pid

    def process_ticks(self):
        return self.pid * 10

    def shell(self, label, *args):
        if label == "null-file":
            path = args[0].split()[3]
            return self.files[path] + "  " + path if path in self.files else "absent"
        return {
            "null-version": "versionCode=2645521 primaryCpuAbi=arm64-v8a",
            "null-apk": "package:/data/app/~~123/com.manjuu.promilia-456/base.apk",
            "null-uid": self.user,
            "null-boot": "testboot",
            "null-read-property": self.props.get(args[-1], ""),
        }[label]

    def _adb(self, label, args, timeout, mutating=False):
        self.calls.append(label)
        if label == self.fail:
            return SimpleNamespace(succeeded=False)
        out = ""
        if label == "null-adb-identity":
            self.user = "0" if args[0] == "root" else "2000"
        elif label == "null-check-uid":
            out = self.user
        elif label == "null-game-pid" and not self.pid:
            return SimpleNamespace(succeeded=False, returncode=1, timed_out=False, stdout="", stderr="")
        elif label == "null-game-pid":
            out = str(self.pid)
        elif label == "null-game-stop":
            self.pid = None
        elif label == "null-set-property":
            self.props[args[-2]] = args[-1].replace("'", "")
        elif label == "null-stage":
            self.files[args[-1]] = DIGEST
        elif label == "null-install":
            self.files[args[-1]] = self.files[args[-2]]
        elif label == "null-clean":
            del self.files[args[-1]]
        elif label != "null-mode":
            raise AssertionError(label)
        return SimpleNamespace(succeeded=True, stdout=out)

    def game(self, launch, timeout, require_cold):
        assert launch and require_cold and not self.pid
        self.game_pid = self.pid = 91 if self.props[ROUTE] else 92
        self.game_ticks = self.process_ticks()


@pytest.fixture
def env(tmp_path):
    with (
        patch("apas.null_runtime.verify", side_effect=lambda path: path),
        patch("apas.null_runtime.time.sleep"),
    ):
        yield NullEnvironment(Guest(), tmp_path, "binding", "0" * 32)


def start(env):
    env.prepare(restart=True, restore_game=True, fps=12)


def test_build_does_not_trust_filename(tmp_path):
    path = tmp_path / "libVkLayer_apas_observer.so"
    path.write_bytes(b"bad")
    with pytest.raises(ConsoleError):
        verify(path)


def test_restore_after_process_restart(env):
    start(env)
    assert env.b.props == {ROUTE: LAYER, FPS: "91:12"} and env.b.user == "2000"
    env.activated()
    assert not env.b.props[ROUTE]
    new = NullEnvironment(env.b, env.path.parent, env.binding, env.token)
    new.restore()
    assert not env.path.exists() and not env.b.files
    assert env.b.user == "2000" and env.b.pid == 92 and not any(env.b.props.values())


@pytest.mark.parametrize(
    "command", ["null-stage", "null-install", "null-mode", "null-game-stop", "null-set-property"]
)
def test_rollback(env, command):
    env.b.fail = command
    with pytest.raises(ConsoleError):
        start(env)
    env.b.fail = None
    env.restore()
    assert env.b.user == "2000" and not env.b.files and env.b.pid in (90, 92)
    assert not any(env.b.props.values()) and not env.path.exists()


def test_refuse_foreign_state(env):
    env.b.props[ROUTE] = "someone"
    with pytest.raises(ConsoleError):
        start(env)
    assert not env.b.calls
    env.b.props[ROUTE] = ""
    with pytest.raises(ConsoleError):
        env.prepare(restart=False, restore_game=True, fps=12)
    assert not env.path.exists()
    env.b.files[env.target] = DIGEST
    with pytest.raises(ConsoleError):
        start(env)
    env.restore()
    assert env.b.files[env.target] == DIGEST and env.b.pid == 90


@pytest.mark.parametrize("item", ["file", "pid", "prop", "binding"])
def test_do_not_overwrite_changed_session(env, item):
    start(env)
    if item == "file":
        env.b.files[env.target] = "different"
    if item == "pid":
        env.b.pid = 77
    if item == "prop":
        env.b.props[ROUTE] = "other"
    if item == "binding":
        env.binding = "changed"
    with pytest.raises(ConsoleError):
        env.restore()
    assert env.path.exists() and env.b.user == "2000"
    if item == "file":
        assert env.target in env.b.files
    if item == "pid":
        assert env.b.pid == 77
    if item == "prop":
        assert env.b.props[ROUTE] == "other"


def test_observer_progress():
    a = snapshot()
    a.update(thread_name="UnityMain")
    a["render"]["fps_limit"] = 12
    validate(a, 42, 5.2, 12)
    assert not advanced(a, a)
    assert advanced(a, {**a, "generation": 21, "frame": 101, "monotonic_ms": 6000})
    for bad in ({"pid": 41}, {"main_thread": False}, {"generation": False}, {"error_count": 1}):
        with pytest.raises(ConsoleError):
            validate({**a, **bad}, 42, 5.2, 12)
    for bad in (
        {"backend": "normal"},
        {"skip": False},
        {"present_errors": 1},
        {"skipped": 99},
        {"fps_limit": 15},
    ):
        with pytest.raises(ConsoleError):
            validate({**a, "render": {**a["render"], **bad}}, 42, 5.2, 12)
    with pytest.raises(ConsoleError):
        validate(a, 42, 7.5, 12)


def test_package_changed_during_cleanup(env):
    start(env)
    env.b.user = "0"
    with patch.object(env, "_package", side_effect=ConsoleError("changed")), pytest.raises(ConsoleError):
        env.restore()
    assert not any(env.b.props.values())
    assert env.b.user == "2000" and env.b.pid == 91 and env.path.exists()
    assert env.target in env.b.files


def test_reboot_requires_idle_guest_and_keeps_its_identity(env):
    start(env)
    with patch.object(env, "_boot", return_value="a" * 64):
        with pytest.raises(ConsoleError):
            env.restore()
        assert env.b.pid == 91 and env.path.exists()
        env.b.pid = None
        env.b.user = "0"
        with pytest.raises(ConsoleError):
            env.restore()
        env.b.props = {ROUTE: "", FPS: ""}
        env.restore()
        assert env.b.pid is None and env.b.user == "0"
        assert not env.b.files and not env.path.exists()


def test_no_original_does_not_restart_game(env):
    env.b.pid = None
    start(env)
    env.restore()
    assert not env.b.pid and not env.b.files and not env.path.exists()


def test_tampered_recovery_record_no_mutation(env):
    start(env)
    env.path.write_text("{}", encoding="utf8")
    env.b.calls.clear()
    with pytest.raises(ConsoleError):
        env.restore()
    assert not env.b.calls and env.path.exists()


def screen(state, number, *, leave=False):
    s = snapshot()
    s.update(
        graphics=[],
        texts=[],
        buttons=[],
        tmp_texts=[],
        texts_truncated=False,
        graphics_truncated=False,
        buttons_truncated=False,
        frame=100 + number,
        generation=20 + number,
        monotonic_ms=5000 + number * 800,
    )
    s["farm"]["inHome"] = int(leave)
    if state == "login":
        s["graphics"] = [text(nav.LOGIN[1:], "", 80, [853, 502])]
        s["tmp_texts"] = [text(nav.LOGIN[1:] + "/Text", "开始旅程", 81)]
    else:
        s["graphics"] = [
            text("pageMainCity" + nav.HOME + ("_ExitHome" if leave else ""), "", 92, [211, 178])
        ]
    if state == "confirm":
        root = "pageCommonTip" + nav.TIP
        s["tmp_texts"] = [
            text(
                root + "content/scrollview/viewport/verLayout/txt_content",
                "是否要离开家园？" if leave else "是否要进入家园？",
                93,
            ),
            text(root + "btnGroup/btn_cancel/animroot/bg/sorting/text", "取消", 94),
            text("pageCommonTip" + nav.CONFIRM, "确认", 95, [889, 461]),
        ]
    return s


def fake_observer(samples):
    stream = iter(samples)
    return SimpleNamespace(
        b=SimpleNamespace(sleep=lambda _: None, world=lambda: True), sample=lambda: next(stream)
    )


def test_bounded_navigation_roundtrip():
    states = [
        ("login", 0),
        ("hud", 0),
        ("hud", 0),
        ("confirm", 0),
        ("hud", 1),
        ("hud", 1),
        ("confirm", 1),
        ("hud", 0),
    ]
    o = fake_observer(
        [
            screen(k, i, leave=leave)
            for i, (k, leave) in enumerate(item for pair in states for item in (pair, pair))
        ]
    )
    taps = []
    with patch.object(nav, "tap", side_effect=lambda _, xy: taps.append(xy)):
        nav.enter_world(o, 10)
        nav.navigate_home(o, 10)
        nav.navigate_home(o, 10, leave=True)
    assert taps == [(638, 556), (211, 178), (889, 461), (211, 178), (889, 461)]


@pytest.mark.parametrize("bad", ["overlay", "moved", "truncated", "duplicate", "missing", "other"])
def test_no_unverified_input(bad):
    s = screen("login", 0)
    if bad == "overlay":
        s["buttons"].append(text("pageShop/confirm", "", 99))
    elif bad == "moved":
        s["graphics"][0]["pivot720"][0] += 20
    elif bad == "truncated":
        s["buttons_truncated"] = True
    elif bad == "duplicate":
        s["graphics"] *= 2
    elif bad == "missing":
        s["tmp_texts"] = []
    else:
        s["tmp_texts"][0]["text"] = "购买"
    with pytest.raises(ValueError):
        nav.login_key(s)


def test_wrong_prompt_times_out_without_retry_or_confirmation():
    tip = screen("confirm", 2)
    tip["tmp_texts"][0]["text"] = "是否确认购买？"
    o = fake_observer([screen("hud", 0), screen("hud", 1), tip, tip])
    with patch.object(nav, "tap") as tap, patch.object(nav.time, "monotonic", side_effect=range(10)):
        with pytest.raises(ConsoleError):
            nav.navigate_home(o, 3)
        tap.assert_called_once_with(o, (211, 178))


def test_stale_or_inconsistent_target_never_tapped():
    second = screen("login", 1)
    second["graphics"][0]["instance_id"] += 1
    o = fake_observer([screen("login", 0), second, second])
    with patch.object(nav, "tap") as tap, patch.object(nav.time, "monotonic", side_effect=range(10)):
        with pytest.raises(ConsoleError):
            nav.enter_world(o, 4)
        tap.assert_not_called()
