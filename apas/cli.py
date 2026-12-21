"""Loopback CLI sharing the WebUI and terminal instance, settings and event protocol."""

import argparse
import json
import sys
import time
from dataclasses import asdict
from datetime import datetime

from autoscript.client import Client
from autoscript.files import ConsoleError, check

STATES = {
    "idle": "待命",
    "running": "运行中",
    "starting": "启动中",
    "stopping": "交接中",
    "sleeping": "休眠中",
    "paused": "已暂停",
    "queued": "排队中",
    "unknown": "待核实",
    "failed": "失败",
    "error": "读取失败",
}


def queue_lines(packet):
    if not packet["nodes"]:
        return ["当前仅观测，未加入队列"]
    node = packet["nodes"][0]
    lines = [f"本机槽位 {node['used']}/{node['slots']}"]
    for i in packet["instances"]:
        row = next(r for r in node["profiles"] if r["id"] == i["key"])
        suffix = ""
        if row["position"]:
            suffix = f" · 第 {row['position']} 位"
        elif row["wake_at"]:
            suffix = datetime.fromtimestamp(row["wake_at"]).strftime(" · %H:%M:%S 唤醒")
        lines.append(f"{i['id'] + 1}  {i['name']}  {STATES[i['status']]}{suffix}")
    return lines


def stock_lines(farm):
    lines = [
        f"{s['name'] or '#' + str(s['item'])} · {s['grade'] or '—'} 星    × {s['quantity']}"
        + ("   库存偏低" if s.get("low") else "")
        for s in farm["stock"]
    ]
    for key, title in [("queue", "小屋排队"), ("pending", "待领产物")]:
        lines += ["", title, *[f"#{s['item']}   × {s['quantity']}" for s in farm[key]]]
        if not farm[key]:
            lines.append("暂无")
    lines.append(f"经验 {farm['exp'] if farm['exp'] is not None else '未知'}")
    lines.append(
        "工位  "
        + "  ".join(
            f"{name} " + ("未知" if v is None else "已驻守" if v else "无人")
            for name, v in zip(("播种", "浇水", "收割"), farm["workers"])
        )
    )
    return lines


def summary(farm):
    planted = [p["crop"] for p in farm["plots"] if p["crop"]]
    ready = sum(p["state"] == 4 for p in planted)
    return (
        f"田地 {len(farm['plots'])}   生长 {len(planted) - ready}   成熟 {ready}   "
        f"种子 {sum(s['quantity'] for s in farm['stock'])}   待领 {sum(s['quantity'] for s in farm['pending'])}"
    )


def changes_for(entries, doc):
    fields = {
        i["path"]: i for task, _ in doc.panels() for group in doc.groups(task) for i in group["items"]
    }
    changes = []
    for entry in entries:
        path, sep, value = entry.partition("=")
        check(sep and path in fields, "请使用 settings 列出的字段，格式为 路径=值")
        if fields[path]["type"] == "checkbox":
            check(value in ("true", "false"), "开关仅接受 true 或 false")
            value = value == "true"
        changes.append({"path": path, "value": value})
    return changes


PHASES = {
    "paused": "已暂停",
    "error": "异常暂停",
    "running": "执行中",
    "waiting": "等待中",
    "pending": "任务到期",
    "blocked": "无可执行任务",
}
TASK_STATES = {"pending": "已到期", "running": "执行中", "waiting": "已排期", "disabled": "已停用"}


def runtime_lines(runtime):
    title = "本轮托管" if runtime["mode"] == "managed" else "外部连接 · 保留已有实例"
    obs = runtime.get("observer")
    if runtime.get("render") == "null_trial":
        phase = runtime["phase"]
        result = {"unknown": "恢复待核实", "failed": "未通过", "restoring": "恢复中"}.get(phase)
        state = "已恢复" if runtime["restored"] else result or ("已核验" if obs else "核验中")
        title += " · 空渲染 · " + state
    lines = (
        []
        if not obs
        else [f"Vulkan · {obs['fps']} Hz · 采样 {obs['generation']} · 跳过绘制 {obs['skipped']}"]
    )
    return (
        [f"MuMu {runtime['index']} · {title} · {runtime['goal']}"]
        + lines
        + [
            datetime.fromtimestamp(event["at"]).strftime("%H:%M:%S") + "  " + event["detail"]
            for event in runtime["events"]
        ]
    )


def task_lines(plan):
    if not plan:
        return ["当前实例没有 APAS 调度计划"]
    lines = [PHASES[plan["phase"]] + " · UTC+8", plan["warning"]]
    titles = {t["name"]: t["title"] for t in plan["tasks"]}
    groups = {t.get("group", "") for t in plan["tasks"]}
    for group in sorted(groups):
        if group:
            lines.append(f"\n【{group}】")
        for task in plan["tasks"]:
            if task.get("group", "") != group:
                continue
            state = "失败暂停" if task["failures"] >= 3 else TASK_STATES[task["state"]]
            due = task["nextRun"][:19].replace("T", " ")
            effect = "实机收播" if task.get("actions") else "仅预演" if task["name"] == "AutoFarm" else ""
            lines.append(f"  {task['title']}  {state}   {due}   {effect}")
    lines += ["", "最近核验记录"]
    for receipt in plan["history"]:
        label = "通过" if receipt["success"] else "未确认"
        lines.append(
            f"{receipt['at'][5:19].replace('T', ' ')}  {titles[receipt['name']]} · {label}  {receipt['detail']}"
        )
    return lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="APAS 单实例控制台，账号队列仅在 Core 共享模式可用")
    parser.add_argument(
        "command",
        choices=[
            "status",
            "queue",
            "farm",
            "stock",
            "logs",
            "settings",
            "set",
            "tasks",
            "pause",
            "resume",
        ],
    )
    parser.add_argument("changes", nargs="*", help="设置路径=值")
    parser.add_argument("--connect", type=int, default=25560, metavar="PORT")
    parser.add_argument("--shared", action="store_true", help="使用统一后台的 APAS 接口")
    parser.add_argument("-i", "--instance", type=int, default=1)
    parser.add_argument("--json", action="store_true", help="输出 JSON，跟随模式每行一条")
    parser.add_argument("--follow", action="store_true", help="持续读取日志")
    parser.add_argument("--revision", help="set 使用此前查看的设置版本")
    parser.add_argument("--yes", action="store_true", help="确认保存观测设置")
    args = parser.parse_intermixed_args(argv)
    if not args.shared and (args.command == "queue" or args.instance != 1):
        parser.error("账号队列和切换实例仅适用于 --shared 模式")
    index = args.instance - 1
    cmd = args.command
    if cmd in ("pause", "resume"):
        if args.changes:
            parser.error("暂停和恢复不接受额外修改")
        args.changes = ["Plan.Scheduler.Enable=" + ("true" if cmd == "resume" else "false")]
        cmd = "set"
    if args.follow and cmd != "logs" or cmd != "set" and (args.changes or args.yes or args.revision):
        parser.error("参数与命令不匹配")

    def emit(data, lines):
        print(json.dumps(data, ensure_ascii=False) if args.json else "\n".join(lines), flush=True)

    try:
        client = Client(args.connect, shared=args.shared).connect()
        check(0 <= index < len(client.labels), "实例序号超出范围")
        if cmd in ("settings", "set"):
            doc = client.document(index)
            if cmd == "settings":
                rows = [doc.name + " · " + doc.note, "版本 " + doc.revision]
                for task, _ in doc.panels():
                    for group in doc.groups(task):
                        for field in group["items"]:
                            bounds = field.get("bounds")
                            options = (f"{bounds[0]}–{bounds[1]}" if bounds else
                                       "|".join(v[0] for v in field["options"]) or "true|false")
                            rows.append(
                                f"{field['path']}={str(field['value']).lower() if type(field['value']) is bool else field['value']}   {field['title']}  [{options}]"
                            )
                emit(asdict(doc), rows)
            else:
                check(args.yes and args.changes, "请提供修改项及 --yes 确认保存")
                result = client.save(
                    index, args.revision or doc.revision, changes_for(args.changes, doc)
                )
                emit(result, [result["message"], doc.note])
            return 0
        cursor = -1
        while True:
            packet = client.state(index, cursor)
            view = packet["view"]
            farm = view["payload"].get("farm")
            if cmd == "status":
                lines = [
                    f"{i['id'] + 1}  {i['name']}  {STATES[i['status']]}  {i['currentTask']}"
                    for i in packet["instances"]
                ]
                if view["payload"].get("runtime"):
                    lines.extend(runtime_lines(view["payload"]["runtime"]))
                if farm:
                    lines.append(view["name"] + " · " + summary(farm))
                emit(packet, lines)
            elif cmd == "tasks":
                emit(view["schedule"], task_lines(view["schedule"]))
            elif cmd == "queue":
                emit(packet["nodes"], queue_lines(packet))
            elif cmd == "logs":
                logs = view["logs"]
                cursor = logs["cursor"]
                if logs["entries"] or not args.follow:
                    emit(logs, [f"{e['at']}  {e['level']}  {e['text']}" for e in logs["entries"]])
            else:
                check(farm is not None, view["currentTask"] + "，暂无家园数据")
                if cmd == "stock":
                    emit(farm["stock"], stock_lines(farm))
                else:
                    lines = [farm["at"], summary(farm)]
                    for p in farm["plots"]:
                        c = p["crop"]
                        if c or farm["show_empty"]:
                            lines.append(
                                f"{p['block']}-{p['grid']}  "
                                + (
                                    f"{c['name'] or '未知'}  {c['finish'] or '未计时'}"
                                    if c
                                    else "无种子"
                                )
                            )
                    emit(farm, lines)
            if not args.follow:
                return 0
            time.sleep(1)
    except ConsoleError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
