"""MuMu adapter for a shared LocalAgent. Only a trusted host can authorize VM starts."""

from contextlib import ExitStack, contextmanager
from types import SimpleNamespace

from autoscript_core.agent.model import AgentError, Observation, StartRefused, require
from autoscript.files import ConsoleError, lease

from .lifecycle import SessionGuard

from . import mumu


class HomeView:
    """Keep the plan and its observer target stable across fresh MuMu generations."""

    game = "apas"
    source = "device"

    def __init__(self, driver):
        self.current = driver.instance
        self.key = self.current.key
        self.label = self.current.label
        self.goal = self.current.goal
        self.device_binding = self.current.device_binding
        self.plan = None
        self.interval = self.current.interval

    def snapshot(self):
        return self.current.snapshot()


class ManagedSlot:
    def __init__(self, factory, settings_dir):
        self.factory = factory
        self.driver = factory()
        require(self.driver.manage and not self.driver.once, "共享节点只接收明确授权的托管实例")
        self.instance = HomeView(self.driver)
        self.binding = self.driver.binding
        self.resources = self.driver.resources
        self.settings_dir = settings_dir
        self.session = SessionGuard(self.driver)
        self.requested = False
        self.cleared = True

    @contextmanager
    def own(self):
        with ExitStack() as stack:
            try:
                stack.enter_context(self.session.own())
                require(not self.session.token, "请先在 APAS 核对并恢复旧会话")
                require(not self.driver.recovery_path.exists(), "请先用 APAS 恢复原空渲染设置")
                if self.instance.goal == "home" and self.settings_dir:
                    self.settings_dir.mkdir(parents=True, exist_ok=True)
                    stack.enter_context(
                        lease(self.settings_dir.resolve() / (self.instance.device_binding + ".schedule.lock"))
                    )
            except ConsoleError as exc:
                raise AgentError(str(exc)) from None
            yield

    def revision(self):
        return self.instance.plan.revision if self.instance.plan else self.binding

    def cutoff(self, now):
        return None

    def plan(self, _token):
        require(not self.driver.recovery_path.exists(), "存在未恢复的空渲染记录")
        if self.driver.null_render:
            mumu.verify(mumu.ARTIFACT)
        require(self.driver.backend.stopped(), "MuMu 实例或端口已被占用")

    def start(self, token):
        if not self.cleared:
            raise RuntimeError("previous release not verified")
        try:
            new = self.factory()
            require(
                new.manage
                and not new.once
                and new.binding == self.binding
                and new.resources == self.resources
                and new.goal == self.instance.goal
                and new.null_render == self.driver.null_render,
                "MuMu 实例身份变化",
            )
            self.driver = new
            self.plan(token)
        except (ValueError, RuntimeError, OSError) as exc:
            raise StartRefused("MuMu 启动预检失败，请核对实例、端口和恢复记录") from exc
        new.instance.plan = self.instance.plan
        new.instance.interval = self.instance.interval
        self.instance.current = new.instance
        self.session.reserve(token)
        self.requested, self.cleared = False, False
        new.start(token)

    def request_yield(self, token, reason):
        require(token == self.driver.token, "启动标识已改变")
        self.driver.cancel.set()
        self.requested = True

    def observe(self, token):
        if self.cleared:
            return Observation("unknown", detail="上次会话未完成交接，请核对并恢复")
        driver = self.driver
        if token != driver.token or not driver.worker:
            return Observation("unknown", detail="没有可核对的本轮工作进程")
        state = driver.status()
        if driver.worker.is_alive():
            if driver.cancel.is_set() or state["phase"] == "draining":
                return Observation("draining", detail=state["detail"])
            if not state["ready"]:
                return Observation("starting", detail=state["detail"])
            plan = driver.instance.plan
            if plan:
                view = plan.status()
                if view["phase"] == "waiting":
                    return Observation("idle", view["next_run"], view["revision"], state["detail"])
            return Observation("busy", detail=state["detail"])
        try:
            driver.verify_release(token)
        except ConsoleError:
            return Observation("unknown", detail="无法核对本轮释放回执")
        if not driver.prove_stopped(token):
            return Observation("unknown", detail="模拟器退出尚未确认")
        result = Observation("failed" if driver.failure else "stopped", detail=driver.failure or driver.detail)
        self.session.clear(token)
        self.cleared = True
        if result.phase == "failed" or not self.requested:
            return result
        plan = self.instance.plan
        if plan:
            state = plan.status()
            if state["phase"] == "waiting" and state["next_run"] is not None:
                return Observation("released", state["next_run"], state["revision"])
        return Observation("released")

    def prove_stopped(self, token):
        return self.driver.prove_stopped(token)


def factory_for(authorized, *, manager, adb, settings_dir, null_render, timeout):
    def create(profile, options, repo):
        index = options.get("index")
        require(
            set(options) == {"index"}
            and type(index) is int
            and 0 <= index <= 9999
            and profile.id == f"mumu-{index}",
            "APAS 实例标识须与 MuMu 编号一致",
        )
        require(index in authorized, "须在主机命令行逐个指定 --manage-mumu 编号")
        args = SimpleNamespace(
            manager=manager,
            adb=adb,
            manage=True,
            launch_game=False,
            goal="home" if null_render else "foreground",
            timeout=timeout,
            null_render=null_render,
            restart_game=False,
            fps=12,
        )
        return ManagedSlot(lambda: mumu.build(args, index), settings_dir)

    return create
