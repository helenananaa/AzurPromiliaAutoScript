"""Use the shared runtime when installed, otherwise the standalone APAS implementation."""

from importlib.util import find_spec

if find_spec("autoscript_core") is None:
    from autoscript._standalone.adb_device import (
        AdbDeviceSelectionError as AdbDeviceSelectionError,
        _online_serials as _online_serials,
        resolve_adb_serial as resolve_adb_serial,
    )
else:
    from autoscript_core.adb_device import (
        AdbDeviceSelectionError as AdbDeviceSelectionError,
        _online_serials as _online_serials,
        resolve_adb_serial as resolve_adb_serial,
    )
