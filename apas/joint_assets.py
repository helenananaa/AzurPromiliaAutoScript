"""Fetch public Starborn's Archive planner assets. No account data in any request."""
import gzip
import hashlib
import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from threading import Lock
from urllib.request import urlopen

from autoscript.files import ConsoleError, check

ROOT = Path(__file__).resolve().parent
CACHE = ROOT.parent / ".apas-joint.local"
SITE = "https://promilia.wiki"
CHUNKS = "/_next/static/chunks/"
FILES = {
    "worker": (CHUNKS+"2358.477787fab5bb393d.js", "14e3fd0df79fdc8acb40f11b419a38e90a40fc71463d00207201aee9614e1552"),
    "simplex": (CHUNKS+"2606.21fc72af16827469.js", "3fe5f8d39ef216cd7a2cee5e887693dab0545fe28dd47dbbe10c4aa0e9656e9a"),
    "recipes": (CHUNKS+"636-8439e984737ad757.js", "84de60348eaca61422cc9a7bf52f60d2f051bb791f95af0b48271bb728a409a9"),
    "farm": (CHUNKS+"2916-633ea0a2328e587c.js", "51678ae5a08fdfc6cfce4d8e11540ece5f3b7c0eec390832a5853ea59ec69a0b"),
    "production": ("/content/v2/pet-production.json.gz", "8ad487c62c52022dff3001d78d07edea66b05c713aab607d7386aec5de3f4fd0"),
}
_LOCK = Lock()
MISSING = "缺少本地联合规划资源，请先准备已校验的星原档案室缓存"


def cache_present():
    """Cheap availability hint. Verification happens only at explicit solve time."""
    try:
        return all((CACHE / digest).is_file() for _, digest in FILES.values())
    except OSError:
        return False


def fetch(name, *, offline=False):
    path, digest = FILES[name]
    dest = CACHE / digest
    if dest.is_file():
        raw = dest.read_bytes()
    else:
        check(not offline, MISSING)
        with urlopen(SITE + path, timeout=7) as response:
            raw = response.read(2 << 20)
    check(hashlib.sha256(raw).hexdigest() == digest, "星原档案室版本校验失败，请核对缓存或更新适配")
    if not offline and not dest.exists():
        CACHE.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as tmp:
            tmp.write(raw)
        os.replace(tmp.name, dest)
    if name == "production":
        return json.loads(gzip.decompress(raw))
    text = raw.decode()
    if name in ("farm", "recipes"):
        first = "crops" if name == "farm" else "productionBuildings"
        start = text.index('{"packageVersion":"3217420","' + first + '":')
        return json.JSONDecoder().raw_decode(text[start:])[0]
    return text


@lru_cache(maxsize=1)
def assets():
    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            return dict(zip(FILES, pool.map(fetch, FILES)))
    except ConsoleError:
        raise
    except (OSError, ValueError, EOFError) as exc:
        raise ConsoleError("联合规划资源未就绪，请检查网络或运行 python -m apas.joint_assets") from exc


def local_assets():
    """Verify the exact bytes used by this solve. Never populate or repair the cache."""
    try:
        return {name: fetch(name, offline=True) for name in FILES}
    except ConsoleError:
        raise
    except (OSError, ValueError, EOFError) as exc:
        raise ConsoleError("本地联合规划资源无法读取，请核对缓存") from exc


def solve(snapshot, *, data=None):
    # One child at a time. Pinned code and no Node APIs exposed to the Worker.
    # Do not put the snapshot on the command line.
    if data is None:
        data = assets()
    payload = dict(worker=data["worker"], simplex=data["simplex"], snapshot=snapshot)
    if not _LOCK.acquire(blocking=False):
        raise ConsoleError("已有联合规划正在计算，请稍后再试")
    try:
        proc = subprocess.run(
            ["node", "--permission", "--max-old-space-size=256", "-e",
             (ROOT / "joint_worker.cjs").read_text(encoding="utf8")],
            input=json.dumps(payload, allow_nan=False).encode(), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=16, check=True,
            env={k: v for k, v in os.environ.items() if k.upper() in
                 {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "SYSTEMDRIVE"}},
        )
        result = json.loads(proc.stdout)
        check(isinstance(result, dict) and result.get("feasible") is True,
              "当前库存或工时下未得到可行方案，请检查供食与设施")
        return result
    except ConsoleError:
        raise
    except FileNotFoundError as exc:
        raise ConsoleError("未找到 Node.js，联合规划需要 Node 22.13 或更新版本") from exc
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ConsoleError("星原档案室求解失败或超时，未使用备用策略") from exc
    finally:
        _LOCK.release()


if __name__ == "__main__":
    data = assets()
    print("Starborn's Archive ·", len(data["farm"]["crops"]), "crops · verified", len(data), "assets")
