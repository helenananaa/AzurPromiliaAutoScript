"""Opt-in, session-scoped Vulkan configuration for one verified MuMu Android guest."""

from __future__ import annotations

import re
import time
from pathlib import Path

from autoscript.agent.state import atomic_json, fingerprint
from autoscript.files import ConsoleError, check, read_json
from lab.vulkan_layer.farm import PACKAGE

from .null_build import ARTIFACT, DIGEST, NAME, verify

LAYER = "VK_LAYER_APAS_observer"
ROUTE = "debug.vulkan.layers"
FPS = "debug.apas.fps"
VERSION = "apas.null-session/v1"


class NullEnvironment:
    """Adapt ALAS configure/readback/restore to Vulkan. Only touch owned values and files."""

    def __init__(self, backend, directory: Path, binding, token):
        check(re.fullmatch("[0-9a-f]{32}", token), "无效的设备会话")
        self.b = backend
        self.path = directory / f"mumu-{backend.vm.index}.null.json"
        self.binding = binding
        self.token = token
        self.temp = f"/data/local/tmp/apas-{token}.so"
        self.data = None
        self.target = None

    def _save(self, **values):
        self.data.update(values)
        atomic_json(self.path, {**self.data, "checksum": fingerprint(self.data)})

    def _command(self, label, *args, timeout=15):
        self.b.verify()
        result = self.b._adb(label, args, timeout, True)
        check(result.succeeded, "空渲染环境操作未确认 · " + label)
        return result.stdout

    def _uid(self):
        return self.b.shell("null-uid", "id", "-u")

    def _switch(self, uid):
        current = self._uid()
        check(current in ("0", "2000") and uid in ("0", "2000"), "无法核实 ADB 身份")
        if current == uid:
            return
        self._command("null-adb-identity", "root" if uid == "0" else "unroot", timeout=25)
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            time.sleep(0.6)
            self.b.verify()
            self.b._connect_adb_transport()
            value = self.b._adb("null-check-uid", ("shell", "id", "-u"), 4)
            if value.succeeded and value.stdout == uid:
                return
        raise ConsoleError("ADB 权限切换失败")

    def _property(self, key):
        return self.b.shell("null-read-property", "getprop", key)

    def _set(self, key, value):
        check(
            key in (ROUTE, FPS) and (value in ("", LAYER) or re.fullmatch("[0-9]+:[0-9]+", value)),
            "无效的调试属性",
        )
        self._command("null-set-property", "shell", "setprop", key, value or "''")
        check(self._property(key) == value, "调试属性回读不符")

    def _package(self):
        self.b.verify()
        path = self.b.shell("null-apk", "cmd", "package", "path", PACKAGE)
        check(
            re.fullmatch(
                r"package:/data/app/[~a-zA-Z0-9_=-]+/com[.]manjuu[.]promilia-[A-Za-z0-9_=-]+/base[.]apk",
                path,
            ),
            "未核实游戏安装目录",
        )
        details = self.b.shell(
            "null-version", "dumpsys package com.manjuu.promilia | grep -E 'primaryCpuAbi=|versionCode='"
        )
        check(
            re.search(r"\bversionCode=2645521\b", details) and "primaryCpuAbi=arm64-v8a" in details,
            "当前版本或架构未通过空渲染核验",
        )
        self.target = path[len("package:") : -len("base.apk")] + "lib/arm64/" + NAME
        return fingerprint([path, details])

    def _boot(self):
        boot = self.b.shell("null-boot", "cat", "/proc/sys/kernel/random/boot_id")
        check(boot, "未核实 Android 启动标识")
        return fingerprint(boot)

    def _digest(self, path):
        # Both device paths are composed from checked constants and a hex token.
        row = self.b.shell(
            "null-file",
            f"if [ -L {path} ]; then echo linked; elif [ -e {path} ]; then sha256sum {path}; else echo absent; fi",
        )
        if row == "absent":
            return None
        check(row.split() == [DIGEST, path], "文件归属不明，未覆盖或删除")
        return DIGEST

    def _pid(self):
        result = self.b._adb("null-game-pid", ("shell", "pidof", PACKAGE), 5)
        if result.succeeded and re.fullmatch("[1-9][0-9]*", result.stdout):
            return int(result.stdout)
        check(
            result.returncode == 1 and not result.timed_out and not result.stderr and not result.stdout,
            "无法核实当前游戏进程",
        )
        return None

    def _stop(self, pid, ticks):
        self.b.verify()
        self.b.game_pid = pid
        check(self._pid() == pid and self.b.process_ticks() == ticks, "游戏已换进程，未停止新进程")
        self._command("null-game-stop", "shell", "am", "force-stop", PACKAGE)
        for _ in range(20):
            if self._pid() is None:
                self.b.game_pid = self.b.game_ticks = None
                return
            time.sleep(0.25)
        raise ConsoleError("游戏未确认停止")

    def prepare(self, *, restart, restore_game, fps):
        check(not self.path.exists(), "存在待恢复的空渲染会话")
        verify(ARTIFACT)
        check(type(fps) is int and 5 <= fps <= 30, "空渲染帧率须在 5–30 之间")
        apk = self._package()
        uid = self._uid()
        check(uid in ("2000", "0"), "未知 ADB 权限")
        check(self._property(ROUTE) == self._property(FPS) == "", "已有 Vulkan 调试设置，未接管")
        original = self._pid()
        ticks = None
        if original:
            check(restart, "游戏已运行，空渲染需显式允许重启")
            check(self.b.foreground() == original, "游戏不在前台，不中断外部进程")
            self.b.game_pid = original
            ticks = self.b.process_ticks()
        self.data = {
            "schema": VERSION,
            "binding": self.binding,
            "token": self.token,
            "digest": DIGEST,
            "boot": self._boot(),
            "apk": apk,
            "uid": uid,
            "original": original,
            "original_ticks": ticks,
            "restart": bool(original and restore_game),
            "pid": None,
            "ticks": None,
            "fps": "",
            "staging": False,
            "routed": False,
            "starting": False,
        }
        self._save()
        self._switch("0")
        check(self._package() == apk and self._boot() == self.data["boot"], "设备或游戏版本变化")
        check(not self._digest(self.target) and not self._digest(self.temp), "已有同名图形层，拒绝覆盖")
        self._save(staging=True)
        self._command("null-stage", "push", str(verify(ARTIFACT)), self.temp, timeout=25)
        check(self._digest(self.temp) == DIGEST, "暂存文件校验失败")
        self._command("null-install", "shell", "cp", "-n", self.temp, self.target)
        check(self._digest(self.target) == DIGEST, "图形层校验失败")
        self._command("null-mode", "shell", "chmod", "755", self.target)
        self._remove(self.temp)
        if original:
            check(self.b.foreground() == original, "前台已经改变")
            self._stop(original, ticks)
        check(self._pid() is None and not self._property(ROUTE), "设备已被其他会话占用")
        self._save(routed=True)
        self._set(ROUTE, LAYER)
        self._save(starting=True)
        self.b.game(True, 60, require_cold=True)
        requested = f"{self.b.game_pid}:{fps}"
        self._save(pid=self.b.game_pid, ticks=self.b.game_ticks, fps=requested)
        check(not self._property(FPS), "帧率属性已被其他会话修改")
        self._set(FPS, requested)
        self._switch(uid)

    def activated(self):
        """Once Vulkan loaded the layer, stop routing other app starts through it."""
        check(self._property(ROUTE) == LAYER, "观察器启动期间路由发生变化")
        self._set(ROUTE, "")
        self._save(routed=False)

    def _remove(self, path):
        if self._digest(path):
            self._command("null-clean", "shell", "rm", path)
        check(self._digest(path) is None, "图形层文件尚未移除")

    def load(self):
        data, _ = read_json(self.path, "空渲染恢复记录", limit=16384)
        digest = data.pop("checksum", None)
        check(
            digest == fingerprint(data)
            and data.get("schema") == VERSION
            and data.get("binding") == self.binding
            and data.get("token") == self.token
            and data.get("digest") == DIGEST
            and data.get("uid") in ("0", "2000")
            and all(type(data.get(k)) is bool for k in ("restart", "starting", "routed", "staging"))
            and all(re.fullmatch("[0-9a-f]{64}", str(data.get(k))) for k in ("apk", "boot"))
            and (
                (data.get("pid") is None and data.get("ticks") is None and data.get("fps") == "")
                or (
                    all(type(data.get(k)) is int and data[k] > 0 for k in ("pid", "ticks"))
                    and data.get("fps") in {f"{data['pid']}:{fps}" for fps in range(5, 31)}
                )
            ),
            "空渲染恢复记录不匹配",
        )
        self.data = data

    def restore(self):
        if not self.path.exists():
            check(self.data is None, "空渲染恢复记录缺失")
            return
        self.load()
        d = self.data
        self.b.verify()
        same_boot = self._boot() == d["boot"]
        # The original PID, properties and ADB identity do not belong to a new boot.
        if not same_boot:
            check(
                self._package() == d["apk"]
                and self._pid() is None
                and not self._property(ROUTE)
                and not self._property(FPS),
                "Android 已重启，请核对原安装、关闭游戏并检查调试属性",
            )
        uid = d["uid"] if same_boot else self._uid()
        check(uid in ("0", "2000"), "无法核实 ADB 身份")
        self.b.sleep = time.sleep
        failures = []
        try:
            if d["staging"]:
                self._switch("0")
            for name, owned in ((ROUTE, LAYER if d["routed"] else ""), (FPS, d["fps"])):
                try:
                    current = self._property(name)
                    if current:
                        check(same_boot and current == owned, "属性已被外部改写")
                        self._set(name, "")
                except (ValueError, RuntimeError, OSError):
                    failures.append("属性")
            if d["staging"]:
                check(self._package() == d["apk"], "应用变化，保留待核验记录")
                pid = self._pid()
                if pid and (not same_boot or d["starting"]):
                    if same_boot and pid == d["pid"]:
                        self._stop(pid, d["ticks"])
                    else:
                        failures.append("游戏进程")
                for path in (self.temp, self.target):
                    try:
                        self._remove(path)
                    except (ValueError, RuntimeError, OSError):
                        failures.append("文件")
        finally:
            self._switch(uid)
        check(
            not failures
            and not self._property(ROUTE)
            and not self._property(FPS)
            and self._uid() == uid,
            "空渲染清理待核实，保留恢复记录",
        )
        if same_boot and d["staging"] and d["restart"] and self._pid() is None:
            self._save(starting=False)
            self.b.game(True, 60, require_cold=True)
        self.path.unlink()
        self.data = None
