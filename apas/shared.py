"""MuMu adapter for a shared LocalAgent. Only a trusted host can authorize VM starts."""

from contextlib import ExitStack, contextmanager
from types import SimpleNamespace

from autoscript.agent.model import Observation, StartRefused, require
from autoscript.agent.state import Record, lease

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
        self.legacy = mumu.make_node(self.driver)
        self.requested = False
        self.cleared = True

    @contextmanager
    def own(self):
        # Mirror the reservation in the native journal so the original recovery
        # tools still have the exact token after an interrupted null-render run.
        native = self.legacy
        with ExitStack() as stack:
            stack.enter_context(native.journal.own(native.resources))
            records = native.journal.restore(native.identities)
            require(not any(r.token for r in records.values()), "请先在 APAS 核对并恢复旧会话")
            require(not self.driver.recovery_path.exists(), "请先用 APAS 恢复原空渲染设置")
            if self.instance.goal == "home" and self.settings_dir:
                self.settings_dir.mkdir(parents=True, exist_ok=True)
                stack.enter_context(
                    lease(self.settings_dir / (self.instance.device_binding + ".schedule.lock"))
                )
            yield

    def _mirror(self, record):
        self.legacy.journal.save(self.legacy.identities, {self.instance.key: record})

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
        self._mirror(Record("starting", token=token))
        self.requested, self.cleared = False, False
        new.start(token)

    def request_yield(self, token, reason):
        self.driver.request_yield(token, reason)
        self.requested = True

    def observe(self, token):
        if self.cleared:
            return Observation("unknown", detail="上次会话未完成交接，请核对并恢复")
        result = self.driver.observe(token)
        if result.phase not in {"failed", "stopped"}:
            return result
        if not self.driver.prove_stopped(token):
            return Observation("unknown", detail="模拟器退出尚未确认")
        self._mirror(Record("paused"))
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
