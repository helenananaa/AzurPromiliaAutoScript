"""Replay a fixed-cadence, single-scene normal / draw-suppressed / recovery trial."""
from itertools import groupby
from pathlib import Path
import json
import statistics
import sys


def check(condition, message):
    if not condition:
        raise ValueError(message)


def summary(rows):
    blocks = [(skip, list(block)) for skip, block in
              groupby(rows, key=lambda r: r["render"]["skip"])]
    check([k for k, _ in blocks] == [False, True, False], "expected A/B/A")
    check(len({r["tid"] for r in rows}) == 1, "thread changed")
    for a, b in zip(rows, rows[1:]):
        check(b["sec"] > a["sec"] and b["gen"] >= a["gen"]
              and b["present"] - a["present"] == 30 * (b["gen"] - a["gen"]), "bad order")
    for r in rows:
        check(not r["errors"] and not r["render"]["present_errors"]
              and not r["tmp_truncated"], "invalid reading")
        check(r["city"] and r["hp"] and r["tasks"] and not r["map"], "unexpected page")
        check(-.5 < r["sec"] - r["sample_ms"] / 1000 < 6.6, "stale snapshot")
    result = {}
    for label, (skip, block) in zip(("before", "skip", "after"), blocks):
        # A generation is a point in time, not the equally named polling interval.
        # Only measure CPU and GPU intervals bounded by two same-mode snapshots.
        a, b = block[0], block[-1]
        start, end = a["sample_ms"] / 1000, b["sample_ms"] / 1000
        data = [r for r in block if r["sec"] - r["dt"] >= start and r["sec"] <= end]
        check(len(data) >= 5 and end > start, "short phase")
        delta = {k: b["render"][k] - a["render"][k]
                 for k in ("draws", "skipped", "dispatch", "image_to_buffer")}
        check(delta["draws"] > 0 and delta["skipped"] == (delta["draws"] if skip else 0),
              "mixed or inconsistent window")
        seconds = sum(r["dt"] for r in data)
        means = {k: round(sum(r["dt"] * r[k] for r in data) / seconds, 4)
                 for k in ("game_cpu_cores", "host_cpu_cores", "gpu_3d_pct",
                           "dedicated_mib", "shared_mib", "host_ws_mib")}
        means["game_pss_mib"] = round(statistics.mean(r["game_pss_mib"] for r in data
                                                      if r["game_pss_mib"]), 2)
        result[label] = dict(first=a["gen"], last=b["gen"], seconds=round(end-start, 3),
                             polls=len(data), fps=round((b["present"]-a["present"])/(end-start), 2),
                             gpu_median=round(statistics.median(r["gpu_3d_pct"] for r in data), 3),
                             **means, **delta)
    rates = [v["fps"] for v in result.values()]
    check(max(rates) <= min(rates) * 1.1, "mixed frame rates")
    return result


if __name__ == "__main__":
    for name in sys.argv[1:]:
        print(name)
        print(json.dumps(summary([json.loads(line) for line in Path(name).read_text("utf8").splitlines()]),
                         indent=2))
