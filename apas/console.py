"""Host APAS clients. Only explicit local --mumu options may request lifecycle changes."""

import argparse
import asyncio
import socket
import sys
import tempfile
import threading
import webbrowser
from contextlib import ExitStack
from pathlib import Path

import uvicorn

from autoscript.agent.model import AgentError
from autoscript.agent.runtime import background
from autoscript.agent.state import lease
from autoscript.files import ConsoleError
from autoscript.hub import ConsoleHub
from autoscript.server import DIST, create_app

from .demo import mixed
from .observer import LiveInstance, from_file
from .preferences import configure


def device_views(targets, adb):
    devices = set()
    labels = set()
    instances = []
    for i, target in enumerate(targets):
        label, _, serial = target.rpartition("=")
        label = label.strip() or f"设备 {i + 1}"
        serial = serial.strip()
        if not serial or serial in devices or label in labels or len(label) > 32:
            raise ValueError("设备或别名不可为空或重复，别名最长 32 个字符")
        devices.add(serial)
        labels.add(label)
        instances.append(LiveInstance(f"device-{i + 1}", label, adb, serial))
    return instances


def serve(server, sock):
    if sys.platform == "win32":
        # Browser resets on Windows can strand a Proactor transport in Uvicorn's
        # connection set. Device work uses a separate synchronous worker.
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(server.serve(sockets=[sock]))
    else:
        server.run(sockets=[sock])


def main():
    parser = argparse.ArgumentParser(description="APAS 本机控制台 · 默认仅观测")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="跨游戏模拟队列与家园样例")
    source.add_argument("--file", type=Path, help="离线家园或观察器 JSON")
    source.add_argument("--serial", action="append", help="指定 [别名=]设备序列号，可重复")
    source.add_argument(
        "--mumu", nargs="?", const="ask", metavar="INDEX", help="按编号连接已启动的 MuMu 15"
    )
    from . import mumu

    mumu.add_options(parser)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--slots", type=int, choices=(1, 2, 3), help="演示并发槽位数")
    parser.add_argument("--port", type=int, default=25560)
    parser.add_argument("--open", action="store_true", help="在默认浏览器中打开")
    parser.add_argument("--settings-dir", type=Path, help="指定本机观测设置目录，默认仅保留到服务退出")
    parser.add_argument("--api-only", action="store_true", help="仅运行服务，TUI / CLI 无需构建 WebUI")
    args = parser.parse_args()
    if args.mumu is not None:
        if args.mumu == "ask":
            args.mumu = input("MuMu index (Android 15): ").strip()
        if not args.mumu.isascii() or not args.mumu.isdigit() or len(args.mumu) > 4:
            parser.error("需要单个 MuMu 实例编号")
        args.mumu = int(args.mumu)
    if args.mumu is None and (
        args.farm_actions or args.null_render
        or args.fps != 12
        or args.restart_game
        or args.manage
        or args.launch_game
        or args.goal != "foreground"
    ):
        parser.error("模拟器启动选项需要 --mumu")
    if args.manage and args.launch_game:
        parser.error("--launch-game 只用于外部实例")
    if not 1 <= args.port <= 65535 or (args.slots and not args.demo):
        parser.error("端口应为 1–65535，只有演示可设置槽位")
    if args.api_only and args.open:
        parser.error("--api-only 不能同时打开网页")
    if not args.api_only and not (DIST / "index.html").is_file():
        parser.error("请先构建 WebUI，运行 npm run build --prefix webui")
    with ExitStack() as stack:
        sock = stack.enter_context(socket.socket())
        try:
            sock.bind(("127.0.0.1", args.port))
            sock.listen()
        except OSError:
            parser.error("无法监听本机端口，请用 --port 指定其他端口")
        if args.demo:
            tmp = stack.enter_context(tempfile.TemporaryDirectory(prefix="apas-demo-"))
            instances, node = mixed(Path(tmp), args.slots or 1)
            hub = ConsoleHub(instances, node=node, demo=True)
        elif args.mumu is not None:
            try:
                driver = mumu.build(args, args.mumu)
                hub = stack.enter_context(mumu.running(driver, args.settings_dir))
            except (ConsoleError, AgentError) as exc:
                parser.error(str(exc))
            except (OSError, ValueError, RuntimeError):
                parser.error("无法初始化 MuMu，请先运行 python -m apas.mumu --index 编号 预检")
        elif args.file:
            try:
                hub = ConsoleHub([from_file(args.file)])
            except (
                OSError,
                ValueError,
                TypeError,
                LookupError,
                AttributeError,
                ArithmeticError,
                RecursionError,
            ):
                parser.error("无法读取有效的家园快照，请核对文件和场景")
        else:
            try:
                instances = device_views(args.serial, args.adb)
            except ValueError as exc:
                parser.error(str(exc))
            hub = ConsoleHub(instances)

        try:
            if args.serial and args.settings_dir:
                directory = args.settings_dir.resolve()
                directory.mkdir(exist_ok=True, parents=True)
                for inst in instances:
                    stack.enter_context(lease(directory / (inst.device_binding + ".schedule.lock")))
            if args.mumu is None:
                configure(hub, args.settings_dir)
            if args.demo:
                stack.enter_context(background(node, demo=True))
            if args.serial:
                for inst in instances:
                    stack.enter_context(inst)
        except AgentError:
            parser.error("该设备的计划已被其他服务占用，请连接原服务")
        except (ConsoleError, OSError):
            parser.error("观测设置不可用，请检查目录、版本及字段")
        url = f"http://127.0.0.1:{args.port}/"
        print(f"APAS · {hub.mode} · {url}", flush=True)
        if args.open:
            opener = threading.Timer(0.5, webbrowser.open, args=[url])
            opener.start()
            stack.callback(opener.cancel)
        config = uvicorn.Config(
            create_app(hub, args.port, dist=None if args.api_only else DIST),
            host="127.0.0.1",
            port=args.port,
            ws="websockets-sansio",
            timeout_graceful_shutdown=5,
            access_log=False,
            proxy_headers=False,
        )
        serve(uvicorn.Server(config), sock)


if __name__ == "__main__":
    main()
