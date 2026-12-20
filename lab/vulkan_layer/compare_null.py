"""Summarise offline world samples. No device access or raw UI strings."""
import json
from pathlib import Path
from statistics import mean, median
import sys


def read_rows(file):
    return [json.loads(s) for s in Path(file).read_text(encoding="utf8").splitlines()]


def window(rows):
    if len(rows) < 6:
        raise ValueError("short measurement")
    first, last = rows[0], rows[-1]
    null = first["render"].get("backend") == "null_trial"
    cap = first["render"].get("fps_limit")
    for r in rows:
        g = r["render"]
        if r["errors"] or g["present_errors"] or r["tmp_truncated"] or r["tid"] != first["tid"]:
            raise ValueError("observer error, incomplete TMP or thread changed")
        if not (r["city"] and r["hp"] and r["tasks"]) or r["map"]:
            raise ValueError("not a stationary world sample")
        if (g.get("backend") == "null_trial") != null or g.get("fps_limit") != cap:
            raise ValueError("changed backend or cadence")
        if g["skip"] != null or g["skipped"] != (g["draws"] if null else 0):
            raise ValueError("mixed draw conditions")
        if null and (g["initial_clears"] or g["image_to_buffer"]):
            raise ValueError("clear or readback needs separate review")
        if not (-0.5 <= r["sec"] - r["sample_ms"]/1000 < (2 if null else 6.6)):
            raise ValueError("stale observation")
    for a, b in zip(rows, rows[1:]):
        if b["sec"] <= a["sec"] or b["gen"] < a["gen"] or b["present"] < a["present"]:
            raise ValueError("clock or generation regression")
        if (b["gen"] > a["gen"]) != (b["sample_ms"] > a["sample_ms"]):
            raise ValueError("inconsistent generation")
    seconds = (last["sample_ms"] - first["sample_ms"]) / 1000
    if seconds < 5 or last["present"] <= first["present"]:
        raise ValueError("no sustained progress")
    stats = dict(samples=len(rows), generations=len({r["gen"] for r in rows}), cap=cap,
                 seconds=round(seconds, 2), loop_hz=round((last["present"]-first["present"])/seconds, 2),
                 snapshot_ms=round(1000*seconds/(last["gen"]-first["gen"])),
                 gpu_median=round(median(r["gpu_3d_pct"] for r in rows), 4),
                 game_pss_mib=round(mean(r["game_pss_mib"] for r in rows if r["game_pss_mib"]), 2))
    for key in ("game_cpu_cores", "host_cpu_cores", "gpu_3d_pct", "dedicated_mib",
                "shared_mib", "host_ws_mib"):
        stats[key] = round(sum(r[key]*r["dt"] for r in rows)/sum(r["dt"] for r in rows), 4)
    for key in ("draws", "skipped", "dispatch", "submits", "removed_buffers", "commands"):
        if key in last["render"]:
            stats[key] = last["render"][key] - first["render"][key]
    return stats


if __name__ == "__main__":
    for file in sys.argv[1:]:
        print(Path(file).name, json.dumps(window(read_rows(file))))
