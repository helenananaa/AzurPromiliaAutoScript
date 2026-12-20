"""Query the read-only in-process observer snapshot from an explicitly selected device."""
import argparse
import json
import socket
import subprocess
import sys


def read_snapshot(adb, serial, package, pid=None, timeout=6.0):
    prefix = [adb, "-s", serial]
    if pid is None:
        out = subprocess.check_output(
            [*prefix, "shell", "pidof", package], timeout=15
        ).decode().strip().split()
        if len(out) != 1 or not out[0].isdigit():
            raise ValueError("expected one running process for package")
        pid = out[0]
    port = int(subprocess.check_output(
        [*prefix, "forward", "tcp:0", f"localabstract:apas.observer.{pid}"],
        timeout=15,
    ).decode().strip())
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(b"GET /v1/snapshot\n")
            chunks = []
            while True:
                part = sock.recv(65536)
                if not part:
                    break
                chunks.append(part)
    finally:
        subprocess.run([*prefix, "forward", "--remove", f"tcp:{port}"],
                       capture_output=True, timeout=15)
    return json.loads(b"".join(chunks).decode("utf-8"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--adb", default="adb")
    cli.add_argument("--serial", required=True)
    cli.add_argument("--package", default="com.manjuu.promilia")
    cli.add_argument("--pid")
    cli.add_argument("--timeout", type=float, default=6.0)
    cli.add_argument("--brief", action="store_true")
    args = cli.parse_args()
    try:
        snapshot = read_snapshot(args.adb, args.serial, args.package, args.pid, args.timeout)
    except (OSError, ValueError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        print(f"query failed ({type(exc).__name__}): {exc}", file=sys.stderr)
        sys.exit(1)
    if args.brief and isinstance(snapshot.get("buttons"), list):
        arrays = ("buttons", "texts", "tmp_texts", "graphics")
        limits = {"buttons": 6, "texts": 8, "tmp_texts": 8, "graphics": 12}
        summary = {k: v for k, v in snapshot.items() if k not in arrays}
        for key in arrays:
            if isinstance(snapshot.get(key), list):
                summary[key] = snapshot[key][:limits[key]]
        snapshot = summary
    print(json.dumps(snapshot, ensure_ascii=True, indent=2))
