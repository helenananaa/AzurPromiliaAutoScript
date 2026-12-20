"""Read the fixed, one-way HeadlessContract snapshot schema on an explicit device."""

import argparse
import json
import math
import socket
import statistics
import subprocess
import time
from contextlib import contextmanager


SAMPLE = "io.github.alasheadless.unitycontract"
ACTIVITY = SAMPLE + "/com.unity3d.player.UnityPlayerActivity"


def validate(record, pid, previous=None):
    if (record.get("source") != "ALAS.HeadlessContract" or record.get("schema") != 1
            or record.get("pid") != pid):
        raise ValueError("wrong source or PID")
    for key in ("update", "end_of_frame"):
        if type(record[key]) is not int or record[key] <= 0:
            raise ValueError("missing frame data")
        if previous and previous[key] >= record[key]:
            raise ValueError("sample did not advance")
    if record["api"] != 21 or record["size"] != [1280, 720]:
        raise ValueError("unexpected graphics API or display")
    if len(record["panel"]) != 2 or not all(math.isfinite(v) for v in record["panel"]):
        raise ValueError("invalid panel position")
    if not record["text"] or not record["scene"]:
        raise ValueError("invalid Unity text or scene")
    button = record["button"]
    if type(button["interactable"]) is not bool or type(button["generation"]) is not int:
        raise ValueError("invalid button")
    if (button["marker"], button["interactable"], button["generation"]) not in {
        ("contract/button", True, 1), ("contract/button-clicked", False, 2)
    }:
        raise ValueError("inconsistent sample marker")


class Device:
    package = SAMPLE
    address = SAMPLE + ".apas.v1"

    def __init__(self, adb, serial):
        self.prefix = [adb, "-s", serial]

    def adb(self, *args):
        return subprocess.check_output([*self.prefix, *args], timeout=20).decode().strip()

    def foreground(self):
        pid = self.adb("shell", "pidof", self.package)
        focus = self.adb("shell", "dumpsys activity activities | grep topResumedActivity")
        if not pid.isdecimal() or self.package + "/com.unity3d.player.UnityPlayerActivity" not in focus.split():
            raise ValueError("sample not in foreground")
        return int(pid)

    @contextmanager
    def channel(self):
        port = int(self.adb("forward", "tcp:0", "localabstract:" + self.address))
        try:
            yield port
        finally:
            self.adb("forward", "--remove", "tcp:" + str(port))

    def read(self, port, previous=None):
        pid = self.foreground()
        start = time.perf_counter()
        with socket.create_connection(("127.0.0.1", port), timeout=2) as sock:
            with sock.makefile("rb") as stream:
                reply = stream.readline(1025)
        ms = (time.perf_counter() - start) * 1000
        if not reply.endswith(b"\n") or len(reply) > 1024 or ms > 500:
            raise ValueError("missing or late reply")
        if pid != self.foreground() or previous and previous["pid"] != pid:
            raise ValueError("sample process changed")
        record = json.loads(reply)
        self.validate(record, pid, previous)
        return record, round(ms, 2)

    validate = staticmethod(validate)


def measure(device, tap=False):
    data, latencies = [], []
    with device.channel() as port:
        deadline = time.monotonic() + 20
        while True:
            try:
                first, ms = device.read(port)
                break
            except (OSError, ValueError, subprocess.CalledProcessError):
                if time.monotonic() > deadline:
                    raise
                time.sleep(.4)
        data.append(first)
        latencies.append(ms)
        start = time.monotonic()
        while time.monotonic() - start < 17:
            if tap and len(data) == 5:
                if (device.foreground() != first["pid"] or
                        not all(row["button"]["interactable"] for row in data)):
                    raise ValueError("unexpected sample state")
                # ALAS sample's fixed 1280x720 canvas. Guard inside the same shell as the tap.
                device.adb("shell", f'test "$(pidof {SAMPLE})" = "{first["pid"]}" && '
                           f'dumpsys activity activities | grep topResumedActivity | '
                           f'grep -Fq "{ACTIVITY} " && input tap 640 580')
                time.sleep(.35)
            time.sleep(.22)
            row, ms = device.read(port, data[-1])
            data.append(row)
            latencies.append(ms)
    result = dict(samples=len(data), first=data[0], last=data[-1],
                  unique_positions=len({tuple(r["panel"]) for r in data}),
                  scenes=sorted({r["scene"] for r in data}),
                  unique_texts=len({r["text"] for r in data}),
                  before_click=sum(r["button"]["interactable"] for r in data),
                  request_ms=dict(median=round(statistics.median(latencies), 2),
                                  maximum=max(latencies)))
    print(json.dumps(result, indent=2), flush=True)
    if len(data) < 8 or len(result["scenes"]) < 2 or result["unique_positions"] < 4:
        raise ValueError("insufficient scene or panel changes")
    if tap and (result["before_click"] != 5 or data[-1]["button"]["interactable"]):
        raise ValueError("sample click not confirmed")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--adb", default="adb")
    cli.add_argument("--serial", required=True)
    cli.add_argument("--tap-sample", action="store_true")
    args = cli.parse_args()
    measure(Device(args.adb, args.serial), args.tap_sample)
