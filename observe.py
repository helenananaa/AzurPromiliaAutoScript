"""Watch newly emitted Unity events or audit historical MJLog consistency."""

import argparse
import json
import re
import subprocess
import sys
import time
from collections import Counter
from dataclasses import asdict
from datetime import datetime
from statistics import median

from events import Tags, parse
from probe import ACTIVITY, PACKAGE

LOG_DIR = f"/sdcard/Android/data/{PACKAGE}/files/Log/"
HEADER = re.compile(r"^\[\d\d:\d\d:\d\d\.\d{3}\]\[\d+\](.*)$")
UNITY = re.compile(r"^\s*(\d+)\.(\d{6})\s+(\d+)\s+\d+\s+I Unity\s*: (.*)$")
TTL_US = 2_000_000


def audit(records):
    counts, pages, scenes = Counter(), Counter(), Counter()
    delays = {"scene": [], "teleport": []}
    anomalies = Counter()
    sessions = conflicts = unmatched = maximum = 0
    for text in records:
        sessions += 1
        tags = Tags(pages=set())
        flow = ready = None
        for line in text.splitlines():
            if not (m := HEADER.fullmatch(line)) or not (e := parse(m[1])):
                continue
            counts[e.kind] += 1
            if e.kind in ("open", "close"):
                pages[e.name] += 1
            if e.kind == "scene_ready":
                scenes[e.name] += 1
                if flow is None:
                    anomalies["ready_without_start"] += 1
                elif ready is not None:
                    anomalies["multiple_ready"] += 1
                    ready = False
                else:
                    ready = datetime.strptime(line[1:13], "%H:%M:%S.%f")
            if e.kind in ("scene_start", "teleport_start"):
                if flow:
                    anomalies["overlapping_start"] += 1
                flow, ready = e.kind.split("_")[0], None
            if e.kind in ("scene_complete", "teleport_complete"):
                if not ready or e.kind != f"{flow}_complete":
                    anomalies["unpaired_completion"] += 1
                else:
                    end = datetime.strptime(line[1:13], "%H:%M:%S.%f")
                    ms = round((end - ready).total_seconds() * 1000)
                    if ms < 0:
                        anomalies["clock_regression_or_midnight"] += 1
                    else:
                        delays[flow].append(ms)
                flow = ready = None
            tags.feed(e)
        if flow:
            anomalies["unfinished_" + flow] += 1
        conflicts += tags.conflicts
        maximum = max(maximum, tags.max_count)
        unmatched += bool(tags.pages)
    timing = {k: dict(n=len(v), min=min(v), median=median(v), max=max(v))
              for k, v in delays.items() if v}
    return dict(source="historical_only", files=sessions, events=counts,
                distinct_tags=len(pages), tag_events=pages, ready_events=scenes,
                ready_to_completion_ms=timing, anomalies=anomalies,
                conflicts=conflicts, max_count=maximum, files_ending_with_tags=unmatched)


def session(run):
    pid = run("pidof " + PACKAGE).strip()
    if not re.fullmatch(r"[1-9]\d*", pid):
        raise ValueError("game process missing")
    rows = run("dumpsys activity activities | grep topResumedActivity").splitlines()
    if not any(ACTIVITY in row.split() for row in rows):
        raise ValueError("game not foreground")
    return pid


def clock_us(run):
    stamp = run("date +%s.%6N").strip()
    if not re.fullmatch(r"\d{10}\.\d{6}", stamp):
        raise ValueError("device clock unavailable")
    return int(stamp.replace(".", ""))


def recent(text, pid, after, until):
    for line in text.splitlines():
        m = UNITY.fullmatch(line)
        if not m or m[3] != pid:
            continue
        stamp = int(m[1] + m[2])
        if after < stamp <= until and (e := parse(m[4])):
            yield stamp, e


def emit(**values):
    print(json.dumps(values, ensure_ascii=True), flush=True)


def watch(run, seconds):
    pid = session(run)
    cursor = clock_us(run)
    start = previous = time.monotonic()
    deadline = start + seconds
    tags = Tags()
    last_tag_time = None
    emit(status="watching", tags=None)
    while time.monotonic() < deadline:
        time.sleep(min(0.4, max(0, deadline - time.monotonic())))
        # Take the upper bound before dumping. Concurrent writes belong to the next poll.
        upper = clock_us(run)
        now = time.monotonic()
        if upper <= cursor or abs((upper - cursor) / 1e6 - (now - previous)) > 0.5:
            raise ValueError("clock discontinuity")
        if upper - cursor > TTL_US:
            raise ValueError("sampling gap")
        dump = run(f"logcat -d -b main --pid={pid} -v epoch -v usec "
                   "-e 'UITag page=|UIApply active=|SceneReady scene=|GameFlowTask|RealTimePetCatch' "
                   "-s Unity:I")
        if session(run) != pid:
            raise ValueError("game process changed")
        received = clock_us(run)
        if not 0 <= received - upper < TTL_US:
            raise ValueError("stale batch")
        events = list(recent(dump, pid, cursor, upper))
        for stamp, event in events:
            if received - stamp > TTL_US:
                raise ValueError("stale event")
            if last_tag_time is not None and stamp - last_tag_time > TTL_US:
                tags.pages = None
                last_tag_time = None
                emit(status="expired", tags=None)
            tags.feed(event)
            if event.kind in ("open", "close") or event.count == 0:
                last_tag_time = stamp
            emit(event=asdict(event), observed_ms=(received - stamp) // 1000,
                 tags=sorted(tags.pages) if tags.pages is not None else None,
                 conflicts=tags.conflicts)
        if last_tag_time is not None and received - last_tag_time > TTL_US:
            tags.pages = None
            last_tag_time = None
            emit(status="expired", tags=None)
        cursor, previous = upper, now
    emit(status="stopped", tags=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--serial", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--watch", type=int, metavar="SECONDS")
    group.add_argument("--history", action="store_true")
    args = parser.parse_args()

    def run(cmd):
        result = subprocess.run([args.adb, "-s", args.serial, "shell", cmd],
                                timeout=12, capture_output=True, check=True)
        return result.stdout.decode("utf-8", "replace")

    if args.history:
        files = sorted(f for f in run("ls -1 " + LOG_DIR).splitlines()
                       if re.fullmatch(r"MJLog_\d{4}_\d{4}_\d{4}_\d{2}\.log", f))
        if not files:
            raise ValueError("no MJLog sessions")
        emit(**audit(run("cat " + LOG_DIR + f) for f in files))
    elif 1 <= args.watch <= 300:
        watch(run, args.watch)
    else:
        parser.error("--watch requires 1 to 300 seconds")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        emit(status="unavailable", tags=None, reason=reason)
        sys.exit(1)
