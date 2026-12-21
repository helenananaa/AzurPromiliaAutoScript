# SPDX-License-Identifier: GPL-3.0-only
# Extracted from ALAS Headless runtime_backend_adb.py @ d6210e3.
"""Local ADB lifecycle without ANGLE, Redroid or ALAS game dependencies."""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from .runtime_command import RuntimeCommandResult, RuntimeCommandSpec


class RuntimeBackendError(RuntimeError):
    def __init__(self, code: str) -> None:
        if not isinstance(code, str) or re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", code) is None:
            raise ValueError("runtime backend error code is malformed")
        super().__init__(code)
        self.code = code


class RuntimeBackendNotReady(RuntimeBackendError):
    pass


class RuntimeIdentityMismatch(RuntimeBackendError):
    pass


_SERIAL_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]+$")
_PACKAGE_PATTERN = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+$")


def _validate_adb_server_port(port: int) -> None:
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("ADB server port must be an integer in [1, 65535]")


def _validate_adb_identity(serial: str, package: str, component: str) -> None:
    if not all(isinstance(value, str) for value in (serial, package, component)):
        raise ValueError("ADB identity fields must be text")
    if _SERIAL_PATTERN.fullmatch(serial) is None:
        raise ValueError("ADB serial is malformed")
    if _PACKAGE_PATTERN.fullmatch(package) is None:
        raise ValueError("Android package is malformed")
    if not component.startswith(package + "/") or any(char.isspace() for char in component):
        raise ValueError("Android component is malformed")


class AttachedAdb:
    adb_server_port = 5037
    connect_transport = True
    poll_interval_seconds = 1

    def __init__(
        self, executor, adb, serial, package, component, *, monotonic=time.monotonic, sleep=time.sleep
    ):
        _validate_adb_identity(serial, package, component)
        _validate_adb_server_port(self.adb_server_port)
        self.executor, self.adb, self.serial = executor, adb, serial
        self.package, self.component = package, component
        self.monotonic, self.sleep = monotonic, sleep

    def _adb_spec(
        self,
        label: str,
        arguments: Sequence[str],
        timeout_seconds: float = 30.0,
        mutating: bool = False,
    ) -> RuntimeCommandSpec:
        prefix = [self.adb]
        if self.adb_server_port is not None:
            prefix.extend(("-P", str(self.adb_server_port)))
        return RuntimeCommandSpec(
            label,
            tuple(prefix + ["-s", self.serial] + list(arguments)),
            timeout_seconds=timeout_seconds,
            mutating=mutating,
        )

    def _adb(
        self,
        label: str,
        arguments: Sequence[str],
        timeout_seconds: float = 30.0,
        mutating: bool = False,
    ) -> RuntimeCommandResult:
        return self.executor.run(self._adb_spec(label, arguments, timeout_seconds, mutating))

    def _adb_server_spec(
        self,
        label: str,
        arguments: Sequence[str],
        timeout_seconds: float = 30.0,
        mutating: bool = False,
    ) -> RuntimeCommandSpec:
        return RuntimeCommandSpec(
            label,
            tuple([self.adb, "-P", str(self.adb_server_port)] + list(arguments)),
            timeout_seconds=timeout_seconds,
            mutating=mutating,
        )

    def _connect_adb_transport(self) -> RuntimeCommandResult:
        return self.executor.run(
            self._adb_server_spec(
                "adb-connect",
                ("connect", self.serial),
                timeout_seconds=10.0,
                mutating=True,
            )
        )

    @staticmethod
    def _require_success(result: RuntimeCommandResult, failure_code: str) -> str:
        if not result.succeeded:
            raise RuntimeBackendNotReady(failure_code)
        return result.stdout.strip()

    def _wait_for(
        self,
        timeout_seconds: float,
        operation: Callable[[], Mapping[str, Any] | None],
        failure_code: str,
    ) -> Mapping[str, Any]:
        deadline = self.monotonic() + timeout_seconds
        while True:
            value = operation()
            if value is not None:
                return value
            if self.monotonic() >= deadline:
                raise RuntimeBackendNotReady(failure_code)
            self.sleep(min(self.poll_interval_seconds, max(0.0, deadline - self.monotonic())))

    def wait_adb(self, instance: Mapping[str, Any], timeout_seconds: float) -> str:
        def ready() -> Mapping[str, Any] | None:
            if self.connect_transport:
                self._connect_adb_transport()
            result = self._adb("adb-get-state", ("get-state",), timeout_seconds=5.0)
            if result.succeeded and result.stdout.strip() == "device":
                return {"serial": self.serial}
            return None

        self._wait_for(timeout_seconds, ready, "adb-ready-timeout")
        return self.serial

    def wait_android_ready(
        self, instance: Mapping[str, Any], timeout_seconds: float
    ) -> Mapping[str, Any]:
        def ready() -> Mapping[str, Any] | None:
            boot = self._adb(
                "android-boot-completed",
                ("shell", "getprop", "sys.boot_completed"),
                timeout_seconds=5.0,
            )
            packages = self._adb(
                "android-package-manager",
                ("shell", "cmd", "package", "path", "android"),
                timeout_seconds=10.0,
            )
            if (
                boot.succeeded
                and boot.stdout.strip() == "1"
                and packages.succeeded
                and packages.stdout.strip().startswith("package:")
            ):
                return {"boot_completed": True, "package_manager_ready": True}
            return None

        return self._wait_for(timeout_seconds, ready, "android-framework-ready-timeout")
