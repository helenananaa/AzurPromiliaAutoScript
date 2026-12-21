"""Host APAS clients. Only explicit local --mumu options may request lifecycle changes."""

import argparse
import asyncio
import socket
import sys
import threading
import webbrowser
from contextlib import ExitStack
from pathlib import Path

import uvicorn

from autoscript.agent.model import AgentError
from autoscript.agent.state import lease
from autoscript.files import ConsoleError
from autoscript.hub import ConsoleHub
from autoscript.server import DIST, create_app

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


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="APAS 单实例家园控制台", allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--watch-mumu", nargs="?", const="ask", metavar="INDEX",
                        help="只观测一台已运行的 MuMu，游戏关闭时可编辑家园设置")
    source.add_argument("--file", type=Path, help="离线家园或观察器 JSON")
    source.add_argument("--serial", action="append", help="指定一台设备的 [别名=]序列号")
    source.add_argument(
        "--mumu", nargs="?", const="ask", metavar="INDEX", help="按编号连接已启动的 MuMu 15"
    )
    from . import mumu

    mumu.add_options(parser)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--port", type=int, default=25560)
    parser.add_argument("--open", action="store_true", help="在默认浏览器中打开")
    parser.add_argument("--settings-dir", type=Path, help="指定本机观测设置目录，默认仅保留到服务退出")
    parser.add_argument("--api-only", action="store_true", help="仅运行服务，TUI / CLI 无需构建 WebUI")
    args = parser.parse_args(argv)
    if args.serial and len(args.serial) != 1:
        parser.error("独立控制台仅支持一台设备，多实例请使用 AutoScriptCore")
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
    if not 1 <= args.port <= 65535:
        parser.error("端口应为 1–65535")
    for option in ("mumu", "watch_mumu"):
        value = getattr(args, option)
        if value is None:
            continue
        if value == "ask":
            value = input("MuMu index (Android 15): ").strip()
        if not value.isascii() or not value.isdigit() or len(value) > 4:
            parser.error("需要单个 MuMu 实例编号")
        setattr(args, option, int(value))
    if args.api_only and args.open:
        parser.error("--api-only 不能同时打开网页")
    if not args.api_only and not (DIST / "index.html").is_file():
        parser.error("请先构建 WebUI，运行 npm run build --prefix webui")
    return parser, args


def main():
    from . import mumu

    parser, args = parse_args()
    with ExitStack() as stack:
        sock = stack.enter_context(socket.socket())
        try:
            sock.bind(("127.0.0.1", args.port))
            sock.listen()
        except OSError:
            parser.error("无法监听本机端口，请用 --port 指定其他端口")
        if args.mumu is not None:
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
                if args.watch_mumu is not None:
                    inst = mumu.watch_home(args.watch_mumu, args.manager, args.adb)
                else:
                    inst, = device_views(args.serial, args.adb)
            except ConsoleError as exc:
                parser.error(str(exc))
            except (OSError, ValueError, RuntimeError):
                parser.error("请核对所选设备、MuMu 编号和 ADB 环境")
            hub = ConsoleHub([inst])

        try:
            watching = args.serial is not None or args.watch_mumu is not None
            if watching and args.settings_dir:
                directory = args.settings_dir.resolve()
                directory.mkdir(exist_ok=True, parents=True)
                stack.enter_context(lease(directory / (inst.device_binding + ".schedule.lock")))
            if args.mumu is None:
                configure(hub, args.settings_dir)
            if watching:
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
