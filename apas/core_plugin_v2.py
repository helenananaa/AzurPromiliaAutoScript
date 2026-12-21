"""APAS for AutoScriptCore SDK 2.0.0. The shared host owns UI and device lifecycle."""

from autoscript.agent.state import fingerprint
from autoscript.files import ConsoleError
from autoscript_core import AgentError
from autoscript_core.agent.model import require
from autoscript_host.sdk_v2 import Console, GamePlugin, Group, validate_changes

from . import core_plugin as v1
from .workspace_v2 import STATUS, result_page, unavailable, workspace


def _device_label(hub, instance):
    if instance.source == "device":
        kind, binding = "设备", instance.device_binding
    elif instance.source == "demo":
        kind, binding = "模拟设备", hub.node.drivers[instance.key].resources
    else:
        kind, binding = "离线快照", instance.key
    return f"星原{kind} · {fingerprint(['apas', kind, binding])[:10]}"


def _console(hub, index):
    channel = hub.channels[index]
    observing = hub.node is None
    native = v1.console(hub, index, readonly=observing, legacy_sections=False)
    alias = _device_label(hub, channel.instance)
    label = alias if channel.instance.source == "device" else native.label
    writable = native.save is not None
    supported = bool(channel.settings and "HomeProduction" in channel.settings.schema.panels)

    def observed():
        view = channel.instance.snapshot()
        status = view.status if view.status in STATUS else "unknown"
        return status, STATUS[status]

    def read():
        state = native.read()
        state.setdefault("metrics", [])
        return state

    def settings():
        doc = native.settings()
        doc.update(name=label, writable=writable)
        if observing:
            doc["note"] = "观测模式仅支持草稿试算，不保存、不调度。"
        doc["note"] += "联合规划仅在显式试算时使用本地资源，不请求行情或操作游戏。"
        return doc

    def validate(revision, changes, *, draft):
        doc = settings()
        require(type(revision) is str and revision == doc["revision"], "配置版本已变化，请重新载入")
        require(type(changes) is list, "配置格式错误")
        if not draft or changes:
            validate_changes({**doc, "writable": draft or doc["writable"]}, revision, changes)

    def save(revision, changes):
        validate(revision, changes, draft=False)
        try:
            # ConsoleHub.config rechecks the revision and native schema under its lock.
            return native.save(revision, changes)
        except ConsoleError as exc:
            raise AgentError(str(exc)) from None

    def preview(revision, changes):
        validate(revision, changes, draft=True)
        try:
            # The hub copies the draft and captures one snapshot before releasing its lock.
            plan = hub.preview(index, {"revision": revision, "changes": v1.native_changes(changes)})
            page = result_page(plan)
        except ConsoleError as exc:
            page = unavailable(str(exc))
        except (OSError, ValueError, TypeError, LookupError, ArithmeticError):
            page = unavailable("规划数据无法核验，请检查家园快照和本地资源")
        require(channel.settings.revision == revision, "试算期间配置已变化，请重新载入")
        return page

    return Console(
        label, read, settings if native.settings else None, save if writable else None,
        current=native.current, observed=observed if observing else None, device_label=alias,
        workspace=lambda: workspace(channel, alias, writable, supported),
        preview=preview if supported else None,
    )


def bind(node, keys, views, demo, settings):
    require(keys and len(set(keys)) == len(keys), "APAS 实例标识无效")
    if views is not None:
        require(len(views) == len(keys) and all(view.game == "apas" for view in views),
                "APAS 观测实例不匹配")
        if node is not None:
            require({view.key for view in views} == set(keys), "APAS 实例与队列不匹配")
    try:
        hub = v1.make_hub(node, keys, views, demo, settings, explicit_preview=True)
    except ConsoleError as exc:
        raise AgentError(str(exc)) from None
    except (OSError, ValueError, KeyError):
        raise AgentError("请核对 APAS 实例与配置目录") from None
    return Group({key: _console(hub, i) for i, key in enumerate(keys)}, native_hub=hub)


plugin = GamePlugin("apas", bind, v1.demo, v1.factory, v1.observe, v1.validate)
