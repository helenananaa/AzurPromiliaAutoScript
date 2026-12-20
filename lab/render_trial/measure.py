"""Run with python -B -m lab.render_trial.measure. Only queries our sample."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import time

from lab.measure_arm64 import ArmDevice, phase
from lab.vulkan_layer.query import read_snapshot


class TrialDevice(ArmDevice):
    @staticmethod
    def validate(row, pid, previous=None):
        if row["scene"] == "TrialAux" and row["mode"] == 1 and row["count"] == 0:
            row = dict(row, scene="Sample")
        ArmDevice.validate(row, pid, previous)


def capture(device, dest):
    start = time.monotonic()
    rows = []
    with device.channel() as port, dest.open("x", encoding="utf8") as out:
        while time.monotonic() - start < 45:
            try:
                row, latency = device.read(port, rows[-1] if rows else None)
            except (ValueError, OSError, subprocess.CalledProcessError):
                if rows or time.monotonic() - start > 15:
                    raise
                time.sleep(.2)
                continue
            row["latency_ms"] = latency
            if row["presents"] >= 30:
                try:
                    obj = read_snapshot(device.prefix[0], device.prefix[2], device.package,
                                        row["pid"], timeout=1)
                    fields = ("schema", "ready", "reason", "pid", "sampled_tid", "main_thread",
                              "generation", "frame", "error_count", "buttons_truncated", "texts_truncated")
                    row["observer"] = {k: obj[k] for k in fields if k in obj}
                    for k in ("buttons", "texts"):
                        row["observer"][k] = obj.get(k, [])
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    row["observer_error"] = type(exc).__name__
            print(json.dumps(row, separators=(",", ":")), file=out, flush=True)
            if not rows or row["mode"] != rows[-1]["mode"]:
                print(row, flush=True)
            rows.append(row)
            if row["mode"] == 3:
                break
            time.sleep(.10)
    return rows


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_observer(rows):
    # The two sockets are sampled sequentially. Compare independent transitions,
    # not two instants that may straddle a click or a Present.
    generations = {}
    last = 0
    for row in rows:
        if row["presents"] < 30:
            continue
        o = row.get("observer", {})
        check(o.get("schema") == "apas.observer/v1" and o.get("ready") is True, "no observer")
        check(o["pid"] == row["pid"] and o["sampled_tid"] == row["mainTid"]
              and o["main_thread"] is True, "wrong observer thread")
        check(o["error_count"] == 0 and not o["buttons_truncated"] and not o["texts_truncated"],
              "incomplete observer snapshot")
        gen = o["generation"]
        check(gen >= last and gen > 0 and o["frame"] == gen * 30
              and -29 <= o["frame"] - row["presents"] <= 10, "stale observer")
        check(generations.setdefault(gen, o) == o, "generation changed content")
        last = gen
    start, end = [next(r["presents"] for r in rows if r["mode"] == m) for m in (1, 2)]
    sequence, ids, frames = [], [], []
    for o in generations.values():
        if not start < o["frame"] < end:
            continue
        frames.append(o["frame"])
        buttons = o["buttons"]
        texts = {t["name"]: t["text"] for t in o["texts"]}
        check("Heading" in texts and len(buttons) <= 1, "ambiguous UI")
        if not buttons:
            check("Value" not in texts, "retained label")
            state = "absent"
        else:
            button = buttons[0]
            check(button["path"] == "Test panel/SampleButton" and button["active"]
                  and button["instance_id"] != 0, "wrong button")
            uid = button["instance_id"]
            if not ids or ids[-1] != uid:
                ids.append(uid)
            if texts.get("Value") == "Tokens: 7":
                check(button["interactable"], "early disable")
                state = "ready"
            else:
                check(texts.get("Value") == "Tokens: 8", "unexpected quantity")
                if texts.get("Message") == "Covered":
                    check(button["interactable"], "cover changed button")
                    state = "covered"
                else:
                    state = "recreated" if button["interactable"] else "disabled"
        if not sequence or sequence[-1] != state:
            sequence.append(state)
    check(len(ids) == 2 and sequence == ["ready", "covered", "disabled", "absent", "recreated"],
          f"incomplete observer lifecycle: {sequence}")
    return dict(generations=len(generations), skip_present_frames=frames,
                button_game_objects=ids, phases=sequence)


def analyse(rows):
    check(len(rows) > 10, "short capture")
    pid = rows[0]["pid"]
    prev = None
    phases, modes = [], []
    for r in rows:
        TrialDevice.validate(r, pid, prev)
        check(r["mask"] == 31 and r["failures"] == 0, "missing intercept or failed Present")
        check(r["mainTid"] == rows[0]["mainTid"] == r["presentTid"] > 0, "different threads")
        check(0 <= r["pulseFrame"] <= r["frame"], "invalid snapshot marker")
        if prev:
            for k in ("fixedTicks", "ends", "presents", "draws", "skipped", "reads", "pulseFrame",
                      "elapsed", "clicks", "transitions"):
                check(r[k] >= prev[k], "regression: " + k)
        if not modes or r["mode"] != modes[-1]:
            modes.append(r["mode"])
        if r["scene"] == "Sample":
            p = phase(r, rows[0]["instance"])
            if p != "pending_hit" and (not phases or p != phases[-1]):
                phases.append(p)
                check(r["mode"] == (0 if p == "ready" else 1), "transition outside trial")
        prev = r
    check(modes == [0, 1, 2, 3], "missing control phase")
    check(phases == ["ready", "covered", "disabled", "absent", "recreated"], "UI lifecycle")
    report = {}
    for mode, name in enumerate(("baseline", "skip", "recovery")):
        block = [r for r in rows if r["mode"] == mode]
        # Exclude mode change and stale pixel readings near the boundary.
        data = [r for r in block if r["reads"] > block[0]["reads"] and r["frame"] > 2]
        check(len(data) >= 5, "not enough steady samples")
        a, b = data[0], data[-1]
        changes = {k: b[k] - a[k] for k in ("frame", "fixedTicks", "ends", "presents", "draws",
                                            "skipped", "reads", "pulseFrame")}
        check(changes["draws"] > 0 and changes["skipped"] == (changes["draws"] if mode == 1 else 0),
              "draw forwarding mismatch")
        for k in ("frame", "fixedTicks", "ends", "presents", "pulseFrame"):
            check(changes[k] >= 30, "counter stalled: " + k)
        check(all(r["frame"] - r["pulseFrame"] <= 32 for r in data), "stale Present marker")
        check(len({r["position"]["x"] for r in data}) > 4, "motion stalled")
        if mode == 1:
            check(b["transitions"] == 3 and b["clicks"] == 1, "scene or click failure")
        pixels = sorted({f'{r["pixel"]:06x}' for r in data})
        report[name] = dict(samples=len(data), seconds=round(b["elapsed"] - a["elapsed"], 3),
                            pixels=pixels, **changes)
    check(report["baseline"]["pixels"] == report["recovery"]["pixels"]
          and set(report["baseline"]["pixels"]).isdisjoint(report["skip"]["pixels"]),
          "pixel control mismatch")
    return dict(scope="owned_contract_only", samples=len(rows), phases=phases, windows=report,
                observer=check_observer(rows),
                median_ms=round(statistics.median(r["latency_ms"] for r in rows), 2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--serial", help="capture from an already launched test app, otherwise replay")
    cli.add_argument("--adb", default="adb")
    args = cli.parse_args()
    if args.serial:
        data = capture(TrialDevice(args.adb, args.serial), args.file)
    else:
        data = [json.loads(line) for line in args.file.read_text("utf8").splitlines()]
    print(json.dumps(analyse(data), indent=2))
