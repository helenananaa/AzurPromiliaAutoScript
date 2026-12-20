"""Check a real Unity object lifecycle inside the owned ARM64 test player."""
import argparse
import json
import math
import statistics
import time

if __package__:
    from .measure import Device
else:
    from measure import Device

PACKAGE = "io.local.apas.contract"


class ArmDevice(Device):
    package = PACKAGE
    address = PACKAGE + ".snapshot"

    @staticmethod
    def validate(row, pid, previous=None):
        if (row["source"], row["pid"], row["api"], row["scene"]) != (PACKAGE, pid, 21, "Sample"):
            raise ValueError("incorrect package, process, API or scene")
        if (row["width"], row["height"]) != (1280, 720):
            raise ValueError("unexpected size")
        if type(row["frame"]) is not int or row["frame"] <= (previous["frame"] if previous else 0):
            raise ValueError("stale frame")
        if row["quantity"] not in (7, 8) or not math.isfinite(row["position"]["x"]):
            raise ValueError("unexpected sample values")
        if any(type(row[k]) is not bool for k in ["active", "interactable", "hit"]):
            raise ValueError("invalid flags")
        if row["count"] == 0:
            if row["instance"] or row["active"] or row["hit"] or row["interactable"]:
                raise ValueError("missing target has state")
            return
        if row["count"] != 1 or not row["active"] or not row["instance"]:
            raise ValueError("inactive or ambiguous target")
        if row["label"] != "Tokens: " + str(row["quantity"]):
            raise ValueError("UI and model disagree")


def phase(row, original):
    if row["count"] == 0 and row["quantity"] == 8:
        return "absent"
    flags = row["interactable"], row["hit"], row["top"]
    if row["instance"] == original:
        if row["quantity"] == 7 and flags == (True, True, "SampleButton"):
            return "ready"
        if row["quantity"] == 8 and flags == (True, False, "Cover"):
            return "covered"
        if row["quantity"] == 8 and flags == (False, True, "SampleButton"):
            return "disabled"
    elif row["quantity"] == 8:
        if flags == (True, True, "SampleButton"):
            return "recreated"
        if flags == (True, False, ""):
            return "pending_hit"
    raise ValueError(f"unrecognized state: {row}")


def measure(device, tap):
    previous = None
    phases, positions, elapsed = [], set(), []
    with device.channel() as port:
        deadline = time.monotonic() + 20
        while True:
            try:
                row, ms = device.read(port)
                break
            except (ValueError, OSError):
                if time.monotonic() > deadline:
                    raise
                time.sleep(.35)
        original = row["instance"]
        start = time.monotonic()
        while True:
            name = phase(row, original)
            if not phases or phases[-1] != name:
                print(json.dumps(row), flush=True)
                phases.append(name)
            elapsed.append(ms)
            positions.add(row["position"]["x"])
            if len(elapsed) == 5 and tap:
                if (phases != ["ready"] or device.foreground() != row["pid"]
                        or row["center"] != {"x": 640.0, "y": 530.0}):
                    raise ValueError("sample not ready")
                component = PACKAGE + "/com.unity3d.player.UnityPlayerActivity"
                device.adb("shell", f'test "$(pidof {PACKAGE})" = "{row["pid"]}" && '
                           f'dumpsys activity activities | grep topResumedActivity | '
                           f'grep -Fq "{component} " && input tap 640 530')
            if time.monotonic() - start >= 11:
                break
            previous = row
            time.sleep(.16)
            row, ms = device.read(port, previous)
    expected = ["ready", "covered", "disabled", "absent", "recreated"] if tap else ["ready"]
    print(json.dumps(dict(phases=phases, samples=len(elapsed), positions=len(positions),
                          median_ms=statistics.median(elapsed), max_ms=max(elapsed))))
    if tap and "pending_hit" in phases:
        expected.insert(-1, "pending_hit")
    if phases != expected or len(positions) < 10:
        raise ValueError("incomplete ARM64 object lifecycle")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--serial", required=True)
    parser.add_argument("--tap-sample", action="store_true")
    args = parser.parse_args()
    measure(ArmDevice(args.adb, args.serial), args.tap_sample)
