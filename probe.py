"""Read-only MuMu baseline. Requires an explicitly selected, connected device."""

import argparse
import json
import re
import subprocess
import sys
from xml.etree import ElementTree

PACKAGE = "com.manjuu.promilia"
ACTIVITY = PACKAGE + "/com.unity3d.player.UnityPlayerActivity"


def field(pattern, text):
    match = re.search(pattern, text, re.MULTILINE)
    return match[1] if match else None


def graphics_stats(dump):
    # Multiple packages share this output. Never borrow flags from a neighbour.
    for block in re.split(r"(?m)^\s*appPackageName\s*=\s*", dump)[1:]:
        if block.partition("\n")[0].strip() == PACKAGE:
            return {key: int(value) for key, value in re.findall(
                r"(?m)^\s*(createdVulkanDevice|createdVulkanSwapchain|"
                r"createdGlesContext|angleInUse)\s*=\s*([01])\s*$", block
            )}
    return None


def ui_counts(text):
    match = re.search(r"<hierarchy\b.*?</hierarchy>", text, re.DOTALL)
    if not match:
        return None
    nodes = list(ElementTree.fromstring(match[0]).iter("node"))
    if not nodes or any(node.get("package") != PACKAGE for node in nodes):
        return None
    return {
        "nodes": len(nodes),
        "clickable": sum(n.get("clickable") == "true" for n in nodes),
        "with_text": sum(bool(n.get("text")) for n in nodes),
        "game_views": sum(n.get("content-desc") == "Game view" for n in nodes),
    }


def build_apis(run):
    import UnityPy

    paths = run("pm path " + PACKAGE).splitlines()
    if len(paths) != 1 or not re.fullmatch(
        r"package:/data/app/[\w.~/+=-]+/base\.apk", paths[0]
    ):
        raise ValueError("Expected one base APK")
    path = paths[0].removeprefix("package:")
    data = run(f"unzip -p '{path}' assets/bin/Data/globalgamemanagers", binary=True)
    env = UnityPy.load(data)
    settings, = [obj for obj in env.objects if obj.type.name == "BuildSettings"]
    return settings.read_typetree()["m_GraphicsAPIs"]


def probe(adb, serial, inspect_build):
    def run(command, binary=False):
        result = subprocess.run(
            [adb, "-s", serial, "exec-out", command], capture_output=True,
            check=True, timeout=15,
        )
        return result.stdout if binary else result.stdout.decode("utf-8", "replace")

    def foreground_pid():
        pid = run("pidof " + PACKAGE).strip()
        if not re.fullmatch(r"[1-9]\d*", pid):
            raise ValueError("Game process missing or ambiguous")
        activities = run("dumpsys activity activities")
        if not any("topResumedActivity=" in line and ACTIVITY in line.split()
                   for line in activities.splitlines()):
            raise ValueError("Unity activity is not in the foreground")
        return pid

    pid = foreground_pid()
    package = run("dumpsys package " + PACKAGE)
    report = {
        "android": run("getprop ro.build.version.release").strip(),
        "system_abi": run("getprop ro.product.cpu.abi").strip(),
        "native_bridge": run("getprop ro.dalvik.vm.native.bridge").strip(),
        "game_abi": field(r"primaryCpuAbi=(\S+)", package),
        "version": field(r"versionName=(\S+)", package),
        "version_code": field(r"versionCode=(\d+)", package),
        "gpu": graphics_stats(run("dumpsys gpu")),
    }
    # A PID-filtered log is historical evidence only. Do not infer current UI from it.
    log = run(f"logcat -d -b main --pid={pid} -v raw -s Unity:I")
    report["logged_apis"] = sorted(set(re.findall(
        r"(?m)^Graphics API:\s*(Vulkan|OpenGL ES(?: [\d.]+)?|OpenGLES\d?)\s*$", log
    )))
    if inspect_build:
        report["build_graphics_api_ids"] = build_apis(run)
    report["ui"] = ui_counts(run("uiautomator dump /dev/tty"))
    if foreground_pid() != pid:
        raise ValueError("Game process changed during probe")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb", help="Path to the existing ADB client")
    parser.add_argument("--serial", required=True, help="Exact connected device serial")
    parser.add_argument("--build", action="store_true", help="Read Unity build API IDs (UnityPy)")
    args = parser.parse_args()
    try:
        print(json.dumps(probe(args.adb, args.serial, args.build), indent=2))
    except (OSError, subprocess.SubprocessError, ValueError, ElementTree.ParseError,
            ImportError, KeyError) as exc:
        print(f"Probe failed ({type(exc).__name__}). Check ADB, foreground game"
              " and optional UnityPy dependency.", file=sys.stderr)
        sys.exit(1)
