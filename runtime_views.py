"""Read Android's published view trees and compositor timings, without screenshots or logs."""

import argparse
import json
import re
import subprocess
from xml.etree import ElementTree

from probe import ACTIVITY, PACKAGE, field, graphics_stats


def accessibility(xml):
    match = re.search(r"<hierarchy\b.*?</hierarchy>", xml, re.S)
    if not match:
        raise ValueError("missing accessibility hierarchy")
    nodes = list(ElementTree.fromstring(match[0]).iter("node"))
    if not nodes or any(n.get("package") != PACKAGE for n in nodes):
        raise ValueError("other package in accessibility tree")
    leaves = [n for n in nodes if len(n) == 0]
    game = [n for n in nodes if n.get("content-desc") == "Game view"]
    return {
        "nodes": len(nodes), "leaves": len(leaves), "game_views": len(game),
        "game_descendants": sum(len(list(n.iter("node"))) - 1 for n in game),
        "only_game_leaf": len(game) == 1 and leaves == game,
        "text_nodes": sum(bool(n.get("text")) for n in nodes),
        "clickable": sum(n.get("clickable") == "true" for n in nodes),
    }


def surface_name(dump):
    # Accept only this activity's exact BLAST layer, never an arbitrary shell argument.
    pattern = (r"\b([0-9a-f]+ SurfaceView\[" + re.escape(ACTIVITY)
               + r"\]\(BLAST\)#\d+)(?=\s|[}]|$)")
    found = set(re.findall(pattern, dump, re.M))
    if len(found) != 1:
        raise ValueError("no unique Unity activity surface")
    return found.pop()


def presentations(dump):
    times = set()
    for line in dump.splitlines():
        parts = line.split()
        if len(parts) == 3 and all(f.isdecimal() for f in parts):
            timestamp = int(parts[1])
            if 0 < timestamp < (1 << 63) - 1:
                times.add(timestamp)
    if not times:
        raise ValueError("presentation timestamps unavailable")
    return times


def sample(run):
    def identity():
        pid = run("pidof " + PACKAGE).strip()
        rows = run("dumpsys activity activities").splitlines()
        if not pid.isdecimal() or not any(
            "topResumedActivity=" in line and ACTIVITY in line.split() for line in rows
        ):
            raise ValueError("game not foreground")
        return pid, surface_name(run("dumpsys SurfaceFlinger --list"))

    pid, layer = identity()
    timing = 'dumpsys SurfaceFlinger --latency "' + layer + '"'
    before = presentations(run(timing))
    gfx = run("dumpsys gfxinfo " + PACKAGE)
    activity = run("dumpsys activity " + ACTIVITY)
    if "View Hierarchy:" not in activity or "ACTIVITY " + ACTIVITY not in activity:
        raise ValueError("activity view dump unavailable")
    normal = accessibility(run("uiautomator dump /dev/tty"))
    compact = accessibility(run("uiautomator dump --compressed /dev/tty"))
    gpu = graphics_stats(run("dumpsys gpu"))
    gfx2 = run("dumpsys gfxinfo " + PACKAGE)
    after = presentations(run(timing))
    if identity() != (pid, layer):
        raise ValueError("foreground process or surface changed")
    first = field(r"Total frames rendered:\s*(\d+)", gfx)
    last = field(r"Total frames rendered:\s*(\d+)", gfx2)
    views = field(r"Total attached Views\s*:\s*(\d+)", gfx2)
    newer = [ts for ts in after if ts > max(before)]
    return dict(
        normal=normal, compressed=compact, gpu=gpu,
        unity_player_view="com.unity3d.player.UnityPlayer{" in activity,
        android_views=int(views) if views else None,
        gfxinfo_frames=[int(first), int(last)] if first and last else None,
        new_presentation_times=len(newer),
        presentation_span_ms=round((max(after) - max(before)) / 1e6, 1) if newer else None,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--adb", default="adb")
    cli.add_argument("--serial", required=True)
    args = cli.parse_args()

    def run(cmd):
        result = subprocess.run([args.adb, "-s", args.serial, "exec-out", cmd],
                                capture_output=True, check=True, timeout=15)
        return result.stdout.decode("utf8", "replace")

    try:
        print(json.dumps(sample(run)))
    except (ValueError, OSError, subprocess.SubprocessError, ElementTree.ParseError):
        cli.exit(1, "Observation unavailable. Check the device, foreground game and layer.\n")
