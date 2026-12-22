"""Read typed local files without importing the game runtime or running its launcher."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path


class ConsoleError(ValueError):
    """A safe, user-visible diagnostic. Never include raw file contents."""


def check(condition, message: str) -> None:
    if not condition:
        raise ConsoleError(message)


def _unique(pairs):
    data = {}
    for key, value in pairs:
        check(key not in data, "JSON 对象有重复字段，请检查文件")
        data[key] = value
    return data


def _invalid_number(_):
    raise ConsoleError("JSON 中包含无效数字")


def read_json(path: Path, label: str, *, limit: int = 4 << 20) -> tuple[dict, str]:
    try:
        with path.open("rb") as source:
            check(os.fstat(source.fileno()).st_size <= limit, f"{label} 过大，已跳过")
            raw = source.read(limit + 1)
        check(len(raw) <= limit, f"{label} 过大，已跳过")
        data = json.loads(
            raw.decode("utf-8-sig"), object_pairs_hook=_unique, parse_constant=_invalid_number
        )
        check(isinstance(data, dict), f"{label} 格式错误")
        return data, hashlib.sha256(raw).hexdigest()
    except ConsoleError:
        raise
    except (OSError, ValueError, RecursionError) as exc:
        raise ConsoleError(f"{label} 无法读取，请检查文件是否完整及可访问") from exc


class LeaseError(ConsoleError):
    """An exclusive device or settings lock could not be acquired."""


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic_json(path: Path, value):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            json.dump(value, f, ensure_ascii=False, allow_nan=False, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        for attempt in range(20):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.025)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


@contextmanager
def lease(path: Path):
    # Kernel locks, not PID files. A dead process cannot indefinitely block recovery.
    check(path.resolve() == path, "归属锁路径发生重定向")
    with path.open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise LeaseError("设备或配置正在被另一个服务使用") from None
        yield
