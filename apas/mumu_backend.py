"""Windows MuMu 6 / Android 15. Bind one manager, VM generation, process and TCP endpoint."""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import psutil

from autoscript.adb_device import _online_serials
from autoscript.attached_adb import AttachedAdb
from autoscript.files import ConsoleError, _unique, check, read_json
from autoscript.runtime_command import RuntimeCommandSpec
from lab.vulkan_layer.farm import ACTIVITY, PACKAGE
from observe import recent


def executable(value, expected):
    path = shutil.which(value)
    check(path and Path(path).name.casefold() == expected, "未找到指定的设备管理程序")
    return Path(path).resolve(strict=True)


@dataclass(frozen=True)
class Machine:
    index: int
    created: int
    port: int
    root: Path

    @property
    def serial(self):
        return f"127.0.0.1:{self.port}"


@dataclass(frozen=True)
class Process:
    pid: int
    born: float


def manager_info(executor, manager, index):
    check(type(index) is int and 0 <= index <= 9999, "必须指定单个 MuMu 实例编号")
    result = executor.run(RuntimeCommandSpec("mumu-info", (str(manager), "info", "-v", str(index)), 10))
    check(result.succeeded, "无法查询 MuMu 实例")
    try:
        data = json.loads(result.stdout, object_pairs_hook=_unique)
    except ValueError:
        raise ConsoleError("MuMu 返回的实例信息无效") from None
    check(
        isinstance(data, dict)
        and data.get("index") == str(index)
        and type(data.get("error_code")) is int
        and data["error_code"] == 0
        and data.get("android_version") == "15.0"
        and type(data.get("created_timestamp")) is int
        and data["created_timestamp"] > 0
        and type(data.get("is_process_started")) is bool
        and type(data.get("is_android_started")) is bool
        and (data["is_process_started"] or not data["is_android_started"]),
        "MuMu 实例信息不完整或非 Android 15",
    )
    return data


def load_machine(manager, index, data):
    root = (manager.parents[1] / "vms").resolve(strict=True)
    config = root / f"MuMuPlayer-15.0-{index}" / "configs" / "vm_config.json"
    check(config.resolve() == config, "MuMu 实例目录发生重定向")
    raw, _ = read_json(config, "MuMu 设备配置")
    try:
        port = raw["vm"]["nat"]["port_forward"]["adb"]["host_port"]
    except (TypeError, KeyError):
        raise ConsoleError("没有可核对的 MuMu ADB 端口") from None
    check(
        re.fullmatch(r"[1-9][0-9]{0,4}", str(port)) and 1024 <= int(port) <= 65535 and int(port) != 5037,
        "MuMu ADB 端口无效",
    )
    return Machine(index, data["created_timestamp"], int(port), root)


def process_identity(manager, vm, data):
    pid = data.get("pid")
    check(type(pid) is int and pid > 0, "未能确认模拟器 PID")
    try:
        p = psutil.Process(pid)
        expected = manager.parents[1] / "nx_device" / "15.0" / "shell" / "MuMuNxDevice.exe"
        args = p.cmdline()
        check(
            Path(p.exe()).resolve() == expected
            and args.count("-v") == args.count("--vm") == 1
            and args[args.index("-v") + 1] == str(vm.index)
            and args[args.index("--vm") + 1] == f"MuMuPlayer-15.0-{vm.index}",
            "MuMu 进程与所选实例不符",
        )
        ref = Process(pid, p.create_time())
        check(p.is_running(), "模拟器进程已变化")
        return ref
    except (psutil.Error, IndexError, OSError):
        raise ConsoleError("无法核实模拟器进程") from None


def listeners(port):
    try:
        return {
            (c.pid, c.laddr.ip)
            for c in psutil.net_connections("tcp")
            if c.status == psutil.CONN_LISTEN and c.laddr.port == port
        }
    except psutil.Error:
        raise ConsoleError("无法核实 ADB 端口归属") from None


def world_complete(text, pid, after, until):
    """Accept only one ordered scene transition in this process after the launch boundary."""
    first = ready = None
    complete = False
    for _, event in recent(text, str(pid), after, until):
        if event.kind in ("scene_start", "teleport_start", "unknown_format") or (
            event.kind == "open" and event.name == "pagePlatformLogin"
        ):
            first = event.frame if event.kind == "scene_start" else None
            ready = None
            complete = False
        elif event.kind == "scene_ready":
            ready = event.frame if first is not None and event.frame >= first else None
            complete = False
        elif event.kind == "scene_complete":
            complete = ready is not None and event.frame >= ready
            first = ready = None
    return complete


class MuMuBackend(AttachedAdb):
    def __init__(self, executor, index, manager="MuMuManager.exe", adb="adb"):
        check(os.name == "nt", "MuMu 托管仅支持 Windows")
        check(
            not any(
                os.environ.get(k)
                for k in ("ADB_SERVER_SOCKET", "ANDROID_ADB_SERVER_PORT", "ANDROID_ADB_SERVER_ADDRESS")
            ),
            "托管模式需要本机默认 ADB 服务",
        )
        self.manager = executable(manager, "mumumanager.exe")
        self.vm = load_machine(self.manager, index, manager_info(executor, self.manager, index))
        self.ref = None
        self.owned = False
        self.attempted = False
        self.game_pid = None
        self.game_ticks = None
        self.boundary = None
        super().__init__(executor, str(executable(adb, "adb.exe")), self.vm.serial, PACKAGE, ACTIVITY)

    def info(self):
        data = manager_info(self.executor, self.manager, self.vm.index)
        check(load_machine(self.manager, self.vm.index, data) == self.vm, "模拟器创建标识或端口已变化")
        return data

    def stopped(self):
        data = self.info()
        if data["is_process_started"] or data.get("pid") or listeners(self.vm.port):
            return False
        return not (self.ref and psutil.pid_exists(self.ref.pid))

    def _identity(self, data):
        proc = process_identity(self.manager, self.vm, data)
        check(self.ref is None or self.ref == proc, "模拟器进程已更换，禁止继续操作")
        return proc

    def verify(self):
        data = self.info()
        check(
            self.ref is not None and data["is_process_started"] and self._identity(data) == self.ref,
            "原模拟器会话已结束",
        )
        check(
            data["is_android_started"]
            and data.get("adb_host_ip") == "127.0.0.1"
            and data.get("adb_port") == self.vm.port
            and listeners(self.vm.port) == {(self.ref.pid, "127.0.0.1")},
            "ADB 未就绪或端口归属不匹配",
        )

    def _control(self, action):
        check(action in ("launch", "shutdown"), "不支持的模拟器操作")
        command = RuntimeCommandSpec(
            "mumu-" + action, (str(self.manager), "control", "-v", str(self.vm.index), action), 30, True
        )
        result = self.executor.run(command)
        check(result.succeeded, "模拟器命令未确认")
        try:
            response = json.loads(result.stdout, object_pairs_hook=_unique)
        except ValueError:
            raise ConsoleError("模拟器命令回执无效") from None
        check(
            isinstance(response, dict)
            and type(response.get("errcode")) is int
            and response["errcode"] == 0,
            "模拟器未确认操作成功",
        )

    def acquire(self, manage):
        if not manage:
            data = self.info()
            check(data["is_process_started"], "外部实例未运行，未启动模拟器")
            self.ref = self._identity(data)
            return
        check(self.stopped(), "实例或端口已被占用，不接管已有进程")
        started = time.time()
        self.attempted = True
        self._control("launch")
        # Do not cancel before establishing ownership; a launch can outlive the manager command.
        deadline = self.monotonic() + 30
        while True:
            data = self.info()
            if data["is_process_started"] and data.get("pid"):
                owner = self._identity(data)
                check(started <= owner.born <= time.time() + 1, "模拟器不是本轮新进程")
                self.ref = owner
                self.owned = True
                return
            check(self.monotonic() < deadline, "启动命令已发出，未能确认进程归属")
            time.sleep(0.5)

    def boot(self, timeout):
        def ready():
            data = self.info()
            check(data["is_process_started"] and self._identity(data) == self.ref, "模拟器启动中断")
            check(not data.get("launch_err_code"), "MuMu 报告启动错误")
            if data["is_android_started"] and data.get("adb_port"):
                self.verify()
                return {"ready": True}
            return None

        self._wait_for(timeout, ready, "mumu-boot-timeout")
        self.wait_adb({}, 20)
        serials = self._require_success(
            self.executor.run(self._adb_server_spec("adb-devices", ("devices",), 5)),
            "adb-devices-failed",
        )
        check(self.serial in _online_serials(serials), "选定设备未在线")
        self.wait_android_ready({}, 30)
        self.verify()

    def shell(self, label, *args):
        return self._require_success(self._adb(label, ("shell", *args), 10), "adb-query-failed")

    def device_time(self):
        raw = self.shell("device-time", "date", "+%s.%6N")
        check(re.fullmatch(r"[0-9]{10}\.[0-9]{6}", raw), "设备时间无效")
        return int(raw.replace(".", ""))

    def game_process(self):
        pid = self._adb("game-pid", ("shell", "pidof", PACKAGE), 5)
        if not pid.timed_out and pid.returncode == 1 and not pid.stdout and not pid.stderr:
            return None
        check(pid.succeeded and re.fullmatch("[1-9][0-9]*", pid.stdout), "未能核实游戏进程")
        return int(pid.stdout)

    def foreground(self):
        pid = self._adb("game-pid", ("shell", "pidof", PACKAGE), 5)
        if not pid.succeeded or not re.fullmatch("[1-9][0-9]*", pid.stdout):
            return None
        activities = self.shell("game-foreground", "dumpsys", "activity", "activities")
        focus = [row for row in activities.splitlines() if "topResumedActivity=" in row]
        if len(focus) == 1 and ACTIVITY in focus[0].split():
            return int(pid.stdout)
        return None

    def process_ticks(self):
        raw = self.shell("game-start-ticks", "cat", f"/proc/{self.game_pid}/stat")
        rest = raw.rpartition(") ")[2].split()
        check(len(rest) > 19 and rest[19].isdigit() and int(rest[19]) > 0, "无法核实游戏进程启动时间")
        return int(rest[19])

    def game(self, launch, timeout, *, require_cold=False):
        self.verify()
        path = self.shell("game-path", "cmd", "package", "path", PACKAGE)
        check(path.startswith("package:"), "目标游戏未安装")
        prior = self._adb("game-before", ("shell", "pidof", PACKAGE), 5)
        check(not (require_cold and prior.succeeded), "冷启动前已有游戏进程")
        self.boundary = self.device_time()
        if prior.succeeded and re.fullmatch("[1-9][0-9]*", prior.stdout):
            self.game_pid = int(prior.stdout)
        elif launch:
            check(
                not prior.timed_out and prior.returncode == 1 and not prior.stdout and not prior.stderr,
                "无法排除已有游戏进程",
            )
            self.verify()
            launch_result = self._adb(
                "game-launch",
                ("shell", "am", "start", "-W", "--es", "unity", "-force-gfx-st", "-n", ACTIVITY),
                60,
                True,
            )
            output = self._require_success(launch_result, "game-launch-failed")
            check("Error:" not in output and "Status: ok" in output, "未确认游戏启动")
        else:
            raise ConsoleError("未发现运行中的游戏，连接模式不会自动启动")

        def ready():
            pid = self.foreground()
            if not pid:
                return None
            check(self.game_pid is None or pid == self.game_pid, "游戏进程已改变")
            return {"pid": pid}

        self.game_pid = self._wait_for(timeout, ready, "game-foreground-timeout")["pid"]
        self.game_ticks = self.process_ticks()
        if prior.succeeded:
            # Scope existing logs to the current guest boot and process, not an old run of this PID.
            hz = int(self.shell("clock-ticks", "getconf", "CLK_TCK"))
            uptime = float(self.shell("guest-uptime", "cat", "/proc/uptime").split()[0])
            check(hz > 0 and 0 < self.game_ticks / hz <= uptime, "无法确认游戏进程时钟")
            self.boundary = self.device_time() - int((uptime - self.game_ticks / hz) * 1_000_000)
        self.verify_game()

    def verify_game(self):
        self.verify()
        check(
            self.game_pid
            and self.foreground() == self.game_pid
            and self.process_ticks() == self.game_ticks,
            "游戏进程或前台已改变",
        )

    def world(self):
        self.verify_game()
        before = self.device_time()
        check(before > self.boundary, "设备时间倒退")
        text = self.shell(
            "world-flow",
            "logcat",
            "-d",
            "-b",
            "main",
            f"--pid={self.game_pid}",
            "-v",
            "epoch",
            "-v",
            "usec",
            "-e",
            "'SceneReady scene=|GameFlowTask|UITag page=pagePlatformLogin'",
            "-s",
            "Unity:I",
        )
        if world_complete(text, self.game_pid, self.boundary, before):
            self.verify_game()
            return True
        return False

    def release(self):
        if not self.owned:
            return not self.attempted
        if self.stopped():
            self.owned = self.attempted = False
            return True
        data = self.info()
        check(data["is_process_started"] and self._identity(data) == self.ref, "归属变化，未关闭模拟器")
        bound = listeners(self.vm.port)
        check(not bound or bound == {(self.ref.pid, "127.0.0.1")}, "端口被其他进程占用，未关闭模拟器")
        # MuMu shutdown selects by index. Check the PID generation again after enumerating ports.
        latest = self.info()
        check(latest["is_process_started"] and self._identity(latest) == self.ref, "关闭前进程已变化")
        self._control("shutdown")
        deadline = self.monotonic() + 40
        while not self.stopped():
            if self.monotonic() >= deadline:
                return False
            time.sleep(0.5)
        self.owned = self.attempted = False
        return True
