"""Single-instance MuMu host. Only a local process launch can grant VM ownership."""

from __future__ import annotations

import argparse
import os
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import Event, RLock, Thread

import psutil

from autoscript.agent.model import AgentError, Observation, Policy, Profile
from autoscript.agent.node import LocalAgent
from autoscript.agent.runtime import drain
from autoscript.agent.state import Journal, atomic_json, fingerprint, lease
from autoscript.attached_adb import RuntimeBackendError
from autoscript.files import ConsoleError, check, read_json
from autoscript.hub import ConsoleHub, Snapshot
from autoscript.runtime_command import RuntimeCommandExecutor, RuntimeExecutionPolicy

from .mumu_backend import MuMuBackend
from .null_build import ARTIFACT, verify
from .null_navigation import enter_world, navigate_home
from .null_observer import NullObserver
from .null_runtime import NullEnvironment
from .observer import LiveInstance
from .preferences import configure
from .tasks import FarmChanges

GOALS = {
    "android": "Android 就绪",
    "foreground": "游戏已在前台",
    "world": "本轮场景已加载",
    "home": "家园已核验",
}
ERRORS = (OSError, ValueError, RuntimeError, psutil.Error)
TIMEOUTS = {
    "mumu-boot-timeout": "等待模拟器启动超时",
    "adb-ready-timeout": "等待 ADB 超时",
    "android-framework-ready-timeout": "等待 Android 就绪超时",
    "game-foreground-timeout": "等待游戏前台超时",
    "game-launch-failed": "游戏启动未确认",
    "adb-query-failed": "设备查询失败",
}


class Cancelled(Exception):
    pass


class HomeMonitor(LiveInstance):
    """Passive single-instance console. Never start a driver or acquire game input rights."""

    def __init__(self, backend):
        index = backend.vm.index
        super().__init__(f"mumu-{index}", f"MuMu · {index}", backend.adb, backend.serial)
        self.backend = backend

    def poll(self):
        try:
            self.backend.verify()
            pid = self.backend.game_process()
            if pid:
                if self._last and self._last["pid"] == pid and self.predict_between_checks():
                    return
                return super().poll()
            view = Snapshot("idle", "模拟器已连接，游戏未运行。可编辑任务设置，等待家园观测。")
            self._last = None
        except ERRORS:
            view = Snapshot("error", "设备或游戏进程未核验，请检查模拟器和 ADB 连接")
        if self.tracker:
            self.tracker.reset()
        with self._lock:
            self._view = view


def watch_home(index, manager, adb):
    backend = MuMuBackend(RuntimeCommandExecutor(), index, manager, adb)
    backend.acquire(False)
    backend.verify()
    return HomeMonitor(backend)


class MuMuInstance(LiveInstance):
    """Expose the same APAS projection, never expose launch arguments to a client."""

    def __init__(self, driver):
        backend = driver.backend
        key = f"mumu-{backend.vm.index}"
        super().__init__(key, f"MuMu · {backend.vm.index}", backend.adb, backend.serial)
        self.driver = driver
        self.goal = driver.goal

    def read_sample(self):
        sample = super().read_sample()
        if self.driver.observer:
            self.driver.observer.accept_home(sample)
        return sample

    def snapshot(self):
        runtime = self.driver.status()
        if runtime["phase"] == "home":
            view = super().snapshot()
            return Snapshot(view.status, view.detail, {**view.payload, "runtime": runtime})
        return Snapshot(runtime["status"], runtime["detail"], {"runtime": runtime})


class MuMuDriver:
    """ALAS GameDriver contract with one pinned MuMu generation and a cooperative worker."""

    def __init__(
        self,
        backend,
        directory,
        *,
        manage=False,
        launch=False,
        goal="foreground",
        timeout=180,
        once=False,
        null_render=False,
        restart_game=False,
        fps=12,
    ):
        check(goal in GOALS and 5 <= timeout <= 1800, "无效的启动目标或超时")
        check(not restart_game or null_render, "仅空渲染可请求替换已运行的游戏")
        check(not null_render or goal != "android", "空渲染需要游戏目标")
        check(type(fps) is int and 5 <= fps <= 30, "帧率必须是 5 至 30 的整数")
        check(null_render or fps == 12, "帧率选项需要 --null-render")
        check(not (null_render and launch), "空渲染已包含游戏启动，请去掉 --launch-game")
        self.null_render = null_render
        self.farm_actions = False
        self.restart_game = restart_game
        self.fps = fps
        self.environment = None
        self.observer = None
        self.restored = False
        self.entered = False
        self.backend = backend
        self.manage, self.launch, self.goal, self.timeout, self.once = (
            manage,
            launch,
            goal,
            timeout,
            once,
        )
        self.directory = Path(directory).resolve()
        vm = backend.vm
        self.binding = fingerprint(
            [str(backend.manager).casefold(), str(vm.root).casefold(), vm.index, vm.created, vm.port]
        )
        self.resources = (f"mumu:{vm.index}", "adb:" + vm.serial)
        self.token = None
        self.worker = None
        self.lock = RLock()
        self.cancel = Event()
        self.finished = Event()
        self.ready = False
        self.safe = False
        self.failure = ""
        self.events = []
        self.phase = "pending"
        self.detail = "等待本机槽位"
        self.instance = MuMuInstance(self)
        self.backend.sleep = self._sleep

    def revision(self):
        return self.instance.plan.revision if self.instance.plan else self.binding

    def cutoff(self, now):
        return None

    def _sleep(self, seconds):
        if self.cancel.wait(seconds):
            raise Cancelled

    def _phase(self, phase, detail):
        with self.lock:
            self.phase, self.detail = phase, detail
            self.events.append({"phase": phase, "at": int(time.time()), "detail": detail})

    def status(self):
        with self.lock:
            status = {
                "stopped": "stopped",
                "detached": "stopped",
                "failed": "failed",
                "unknown": "unknown",
                "draining": "stopping",
                "pending": "idle",
            }.get(self.phase, "running" if self.ready else "starting")
            return {
                "phase": self.phase,
                "detail": self.detail,
                "status": status,
                "index": self.backend.vm.index,
                "mode": "managed" if self.manage else "attached",
                "render": "null_trial" if self.null_render else "external",
                "observer": self.observer.summary() if self.observer else None,
                "restored": self.restored,
                "goal": self.goal,
                "ready": self.ready,
                "released": self.safe,
                "error": self.failure,
                "events": list(self.events),
            }

    def start(self, token):
        check(self.worker is None, "本次生命周期已经启动")
        self.token = token
        self.worker = Thread(target=self._run, name="apas-mumu", daemon=False)
        self.worker.start()

    def request_yield(self, token, reason):
        check(token == self.token, "启动标识已改变")
        self.cancel.set()

    def prove_stopped(self, token):
        if self.worker and self.worker.is_alive() or self.recovery_path.exists():
            return False
        return getattr(self, "recovered_token", None) == token or self.backend.stopped()

    def observe(self, token):
        if token != self.token or not self.worker:
            return Observation("unknown", detail="没有可核对的本轮工作进程")
        state = self.status()
        if self.worker.is_alive():
            if self.cancel.is_set() or state["phase"] == "draining":
                return Observation("draining", detail=state["detail"])
            if not state["ready"]:
                return Observation("starting", detail=state["detail"])
            plan = self.instance.plan
            if plan:
                view = plan.status()
                if view["phase"] == "waiting":
                    return Observation("idle", view["next_run"], view["revision"], state["detail"])
            return Observation("busy", detail=state["detail"])
        if not self.safe:
            return Observation("unknown", detail="释放未核实，保留槽位")
        proof, _ = read_json(
            self.directory / (self.instance.key + ".receipt.json"), "本轮运行回执", limit=65536
        )
        check(
            proof.get("schema") == "apas.mumu/v1"
            and proof.get("token") == token
            and proof.get("binding") == self.binding
            and proof.get("released") is True
            and proof.get("phase") == self.phase
            and proof.get("mode") == state["mode"],
            "收据与本轮启动不匹配",
        )
        return Observation("failed" if self.failure else "stopped", detail=self.failure or self.detail)

    def _home(self):
        view = self.instance
        deadline = time.monotonic() + self.timeout
        consecutive = 0
        while True:
            self.backend.verify_game()
            view.poll()
            snap = LiveInstance.snapshot(view)
            if snap.status == "running" and view._last["pid"] == self.backend.game_pid:
                consecutive += 1
            else:
                consecutive = 0
            if consecutive >= 2:
                self.backend.verify_game()
                return
            check(time.monotonic() < deadline, "未获得两份连续有效的家园快照，请核对观察器和前台场景")
            self._sleep(view.interval())

    @property
    def recovery_path(self):
        return self.directory / (self.instance.key + ".null.json")

    def _launch_null(self):
        b = self.backend
        self._phase("preparing", "核验空渲染构建和原始环境")
        self.environment = NullEnvironment(b, self.directory, self.binding, self.token)
        # Do not cancel between a successful launch and capturing the PID needed to restore it.
        b.sleep = time.sleep
        try:
            self.environment.prepare(
                restart=self.restart_game, restore_game=not self.manage, fps=self.fps
            )
        finally:
            b.sleep = self._sleep
        self._phase("sampling", "等待同一 Unity 主线程的两份空渲染快照")
        self.observer = NullObserver(b, self.fps)
        self.observer.progress(self.timeout)
        self.environment.activated()
        self._phase("observer", "空渲染已核验，已清空临时启动路由")
        if self.goal in ("world", "home"):
            self._phase("waiting", "核对开始旅程页面与场景加载事件")
            enter_world(self.observer, self.timeout)
            self._phase("world", GOALS["world"])
        if self.goal == "home" and self.observer.last["farm"]["inHome"] == 0:
            self._phase("visiting", "核对家园入口和进入家园提示")
            navigate_home(self.observer, self.timeout)
            self.entered = True

    def _restore_null(self):
        if self.environment is None or self.environment.data is None:
            return
        self._phase("restoring", "退出空渲染，核实图形层、系统属性与 ADB 身份")
        self.backend.sleep = time.sleep
        try:
            if self.entered and self.observer:
                # Only undo the transition made by this session. Never click through an overlay.
                try:
                    navigate_home(self.observer, min(self.timeout, 35), leave=True)
                except (ValueError, RuntimeError, OSError):
                    self.failure = self.failure or "未确认离开家园，已停止导航"
        finally:
            self.environment.restore()
            self.restored = True
            self._phase("restored", "已核实图形层移除、属性和 ADB 权限恢复")

    def _session(self):
        b = self.backend
        self._sleep(0)
        self._phase("acquiring", "启动指定的已关机实例" if self.manage else "连接外部实例")
        b.acquire(self.manage)
        self._phase("booting", "核对进程、ADB 与 Android 包管理器")
        self._sleep(0)
        b.boot(self.timeout)
        self._phase("android", GOALS["android"])
        if self.null_render:
            self._sleep(0)
            self._launch_null()
        elif self.goal != "android":
            self._sleep(0)
            b.game(self.launch or self.manage, self.timeout)
            self._phase("foreground", GOALS["foreground"])
        if self.goal == "world" and not self.null_render:
            self._phase("waiting", "核对本轮场景事件，若停在标题页请确认开始旅程")
            deadline = time.monotonic() + self.timeout
            while not b.world():
                check(time.monotonic() < deadline, "没有核实本轮场景加载完成")
                self._sleep(1)
        if self.goal == "home":
            self._phase("waiting", "等待家园场景和已适配的空渲染观察器")
            self._home()
        self.ready = True
        if self.phase != self.goal:
            self._phase(self.goal, GOALS[self.goal])
        view = self.instance
        plan = view.plan
        # A one-pass run processes at most the tasks already due. Long waits belong to the caller.
        due = {r["name"] for r in plan.status()["tasks"] if r["state"] == "pending"} if plan else set()
        while not self.cancel.is_set():
            if plan:
                before = view.snapshot()
                if before.status != "running" and "home_state" not in before.payload:
                    raise ConsoleError("家园快照失效，停止本轮任务")
                if plan.enabled and before.status == "running":
                    if not self.once:
                        view.changes.observe(before.payload["farm"], plan)
                    plan.tick()
                else:
                    view.changes = FarmChanges()
                status = plan.status()
                check(not status["warning"], "任务计划持久化失败")
                if self.once:
                    due.intersection_update(
                        r["name"] for r in status["tasks"] if r["state"] == "pending"
                    )
                    if not plan.enabled:
                        return
                    if not due:
                        check(
                            not any(
                                r["failures"]
                                for r in status["tasks"]
                                if r["enabled"] or r["failures"] >= 3
                            ),
                            "存在未通过核验的任务",
                        )
                        return
            elif self.once:
                return
            self._sleep(view.interval())
            if self.goal == "android":
                b.verify()
            else:
                b.verify_game()
            if self.observer and not plan:
                self.observer.progress(min(self.timeout, 15))
            if plan and (self.once or not view.predict_between_checks()):
                view.poll()
                check(view._last and view._last["pid"] == b.game_pid, "家园进程已改变")

    def _run(self):
        try:
            self._session()
        except Cancelled:
            pass
        except RuntimeBackendError as exc:
            self.failure = TIMEOUTS.get(exc.code, "ADB 状态未核验")
        except ConsoleError as exc:
            self.failure = str(exc)
        except Exception:  # noqa: BLE001 - always clean up, never publish device exceptions
            self.failure = "设备检查异常，未继续执行"
        finally:
            self._phase(
                "draining", "核对模拟器归属并释放" if self.manage else "结束外部连接，保留模拟器"
            )
            try:
                self._restore_null()
                released = self.backend.release()
                if released:
                    phase = "failed" if self.failure else "stopped" if self.manage else "detached"
                    self._phase(
                        phase,
                        self.failure
                        or ("模拟器已停止" if self.manage else "已结束观测，外部实例保持运行"),
                    )
                    atomic_json(
                        self.directory / (self.instance.key + ".receipt.json"),
                        {
                            "schema": "apas.mumu/v1",
                            "token": self.token,
                            "binding": self.binding,
                            **self.status(),
                            "released": True,
                        },
                    )
                    self.safe = True
                else:
                    self._phase("unknown", "无法证明实例已释放，未重试")
            except ConsoleError as exc:
                self._phase("unknown", "恢复未核实，保留占用 · " + str(exc))
            except Exception:  # noqa: BLE001 - missing cleanup evidence must retain the reservation
                self._phase("unknown", "清理或写入回执失败，保留占用，请核对原实例")
            self.finished.set()


def state_directory():
    return Path(os.environ["LOCALAPPDATA"]) / "APAS" / "lifecycle"


def make_node(driver):
    key = driver.instance.key
    return LocalAgent(
        Journal(driver.directory, key),
        Policy(slots=1, start_timeout=driver.timeout * 4 + 180, drain_timeout=180),
        [(Profile(key, "apas", key, "resident", enabled=False), driver)],
    )


@contextmanager
def running(driver, settings_dir):
    """Reserve before boot. A previous token must be reconciled, never adopted."""
    node = make_node(driver)
    view = driver.instance
    with ExitStack() as stack:
        stack.enter_context(node.open(recovery_only=True))
        check(not driver.recovery_path.exists(), "空渲染恢复记录未清除，请先运行 --restore-null")
        check(not node.used, "上一次释放未核实，请先核对实例并执行 --reconcile")
        if driver.null_render:
            verify(ARTIFACT)
        if settings_dir and driver.goal == "home":
            settings_dir = settings_dir.resolve()
            settings_dir.mkdir(parents=True, exist_ok=True)
            stack.enter_context(lease(settings_dir / (view.device_binding + ".schedule.lock")))
        hub = configure(ConsoleHub([view]), settings_dir)
        node.wake(view.key)
        # Same cadence as the ALAS background node. Keep the lock even if a receipt is missing.
        errors = []

        def monitor():
            try:
                while not driver.finished.wait(0.5):
                    node.tick()
            except (AgentError, OSError) as exc:
                errors.append(exc)
                driver.cancel.set()

        monitor_thread = Thread(target=monitor, name="apas-local-agent")
        try:
            node.tick()
            check(driver.worker is not None, "生命周期未启动")
            monitor_thread.start()
            yield hub
        finally:
            driver.cancel.set()
            if driver.worker and driver.worker.ident is not None:
                driver.worker.join()
            if monitor_thread.ident is not None:
                monitor_thread.join()
            drain(node)
            if errors:
                raise AgentError("本机队列记录异常，已停止设备会话") from errors[0]


def restore_pending(driver):
    node = make_node(driver)
    key = driver.instance.key
    with node.open(recovery_only=True):
        token = node.records[key].token
        check(token and driver.recovery_path.exists(), "没有可核对的空渲染恢复记录")
        env = NullEnvironment(driver.backend, driver.directory, driver.binding, token)
        env.load()
        driver.backend.acquire(False)
        driver.backend.boot(driver.timeout)
        env.restore()
        # Explicit recovery ends as an external attachment. It cannot grant shutdown rights.
        driver.recovered_token = token
        node.reconcile(key)


def add_options(parser):
    parser.add_argument("--farm-actions", action="store_true",
                        help="允许家园调度按配置投种和领取，仅限空渲染 home 目标")
    parser.add_argument(
        "--null-render",
        action="store_true",
        help="临时启用已核验的 Vulkan 空渲染层。world/home 目标会导航",
    )
    parser.add_argument(
        "--restart-game", action="store_true", help="允许为本轮空渲染中断并恢复原有前台游戏"
    )
    parser.add_argument("--fps", type=int, default=12, help="空渲染节拍，5–30")
    parser.add_argument("--manager", default="MuMuManager.exe")
    parser.add_argument("--manage", action="store_true", help="仅启动已关机实例，退出时正常关闭本轮实例")
    parser.add_argument("--launch-game", action="store_true", help="外部实例没有游戏进程时允许启动游戏")
    parser.add_argument("--goal", choices=tuple(GOALS), default="foreground")
    parser.add_argument("--timeout", type=int, default=180, help="等待各阶段的秒数，5–1800")


def build(args, index, *, once=False):
    live = getattr(args, "farm_actions", False)
    check(not live or (args.null_render and args.goal == "home" and
                       getattr(args, "settings_dir", None) is not None),
          "--farm-actions 需要 --null-render --goal home 和独立 --settings-dir")
    backend = MuMuBackend(
        RuntimeCommandExecutor(
            RuntimeExecutionPolicy(True, not once or args.manage or args.attach or args.restore_null)
        ),
        index,
        args.manager,
        args.adb,
    )
    driver = MuMuDriver(
        backend,
        state_directory(),
        manage=args.manage,
        launch=args.launch_game,
        goal=args.goal,
        timeout=args.timeout,
        once=once,
        null_render=args.null_render,
        restart_game=args.restart_game,
        fps=args.fps,
    )
    driver.farm_actions = live
    return driver


def main():
    parser = argparse.ArgumentParser(description="APAS 单实例 MuMu 生命周期，默认只读预检")
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--settings-dir", type=Path)
    parser.add_argument("--attach", action="store_true", help="连接已启动的外部实例，不关闭")
    parser.add_argument("--reconcile", action="store_true", help="只核验已停止的实例，不启动、不关闭")
    parser.add_argument(
        "--restore-null", action="store_true", help="恢复中断会话的空渲染设置，保持模拟器运行"
    )
    add_options(parser)
    args = parser.parse_args()
    if (args.null_render or args.restart_game) and not (args.attach or args.manage):
        parser.error("空渲染须明确指定 --attach 或 --manage")
    if sum((args.manage, args.attach, args.reconcile, args.restore_null)) > 1 or (
        args.launch_game and not args.attach
    ):
        parser.error("请选择一种模式，--launch-game 仅用于 --attach")
    try:
        driver = build(args, args.index, once=True)
        if args.restore_null:
            restore_pending(driver)
            print("空渲染环境已恢复，保留模拟器")
        elif args.reconcile:
            check(not driver.recovery_path.exists(), "请先执行 --restore-null 并核实恢复结果")
            node = make_node(driver)
            with node.open(recovery_only=True):
                node.reconcile(driver.instance.key)
            print("已核实模拟器停止，旧槽位已释放")
        elif not (args.manage or args.attach):
            data = driver.backend.info()
            print(f"MuMu {args.index} · Android 15 · 只读预检")
            if data["is_process_started"]:
                driver.backend.acquire(False)
                driver.backend.verify()
                print("已运行，进程与端口匹配，仅允许外部连接")
            else:
                check(driver.backend.stopped(), "设备未停止或端口被占用")
                print("已关机，端口空闲")
        else:
            with running(driver, args.settings_dir) as hub:
                seen = 0
                while True:
                    state = driver.status()
                    for event in state["events"][seen:]:
                        print(event["detail"], flush=True)
                        seen += 1
                    if driver.finished.is_set() and seen == len(driver.status()["events"]):
                        break
                    driver.finished.wait(0.5)
                plan = hub.read(0)["view"]["schedule"]
                if plan:
                    from .cli import task_lines

                    print("\n".join(task_lines(plan)))
            return 0 if driver.ready and driver.safe and not driver.failure else 1
    except KeyboardInterrupt:
        return 130
    except ERRORS as exc:
        print(
            str(exc) if isinstance(exc, (ConsoleError, AgentError)) else "无法核验 MuMu 运行环境",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
