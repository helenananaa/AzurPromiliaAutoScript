"""Build the APAS ARM64 Vulkan trial layer. No ADB or game access."""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import tempfile
from pathlib import Path

from autoscript.files import ConsoleError, check

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "lab/vulkan_layer"
NAME = "libVkLayer_apas_observer.so"
# Lock the exact tested build, not any similarly named shared object.
DIGEST = "e6f6990098e48c5cda700742915a6ea1601b48c9c342853e96f79b1ea8450f5c"


ARTIFACT = ROOT / ".apas-null.local" / DIGEST / NAME


def verify(path):
    check(
        path.is_file() and path.resolve() == path.absolute() and path.stat().st_size < 8 << 20,
        "请先构建本地空渲染层，构建文件必须为普通文件",
    )
    raw = path.read_bytes()
    check(
        raw[:6] == b"\x7fELF\x02\x01"
        and raw[18:20] == b"\xb7\x00"
        and hashlib.sha256(raw).hexdigest() == DIGEST,
        "空渲染层架构或构建指纹不符",
    )
    return path


def build(ndk, output=ARTIFACT):
    compiler = ndk / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    check(compiler.is_file(), "请指定 Android NDK 23.1.7779620 根目录")
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix="build-") as work:
        binary = Path(work) / NAME
        subprocess.run(
            [
                compiler.resolve(),
                "--target=aarch64-linux-android29",
                "-fPIC",
                "-shared",
                "-O2",
                "-Wl,-z,max-page-size=16384",
                "-static-libstdc++",
                "-DAPAS_NULL_TRIAL",
                "-DAPAS_HOME_READ",
                "-DAPAS_NAV_READ",
                "-llog",
                "-o",
                binary.resolve(),
                "lab/vulkan_layer/observer_layer.cpp",
            ],
            cwd=ROOT,
            check=True,
            timeout=120,
        )
        verify(binary)
        if output.exists():
            verify(output)
        else:
            binary.rename(output)
    return verify(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk", type=Path, required=True)
    args = parser.parse_args()
    try:
        build(args.ndk)
    except (OSError, subprocess.SubprocessError, ConsoleError) as exc:
        parser.error(str(exc) if isinstance(exc, ConsoleError) else "空渲染层编译失败")
    print(f"APAS null_trial + home + navigation · ARM64 · {DIGEST}")


if __name__ == "__main__":
    main()
