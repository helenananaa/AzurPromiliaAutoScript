"""Read typed local files without importing the game runtime or running its launcher."""

from __future__ import annotations

import hashlib
import json
import os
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
