# APAS 家园控制台

P0 包含本机队列、共享观测会话和混合游戏演示。P1 提供家园 WebUI。P2 提供终端、CLI 和共享观测设置。P3 提供每个实例内的任务调度、暂停和核验记录。P4 支持 [单实例 MuMu 生命周期](mumu.zh-CN.md)。P4.5 增加 [MuMu 空渲染会话和中断恢复](null-render.zh-CN.md)。网页只能修改本机偏好和检查计划。MuMu 的启动授权仅来自主机命令行，网页和设置文件不能请求启动、关机或切换账号。

## 首次安装

使用 Python 3.12 和 Node.js 24，在 APAS 仓库根目录执行。WebUI 依赖与游戏实验分开安装。

```powershell
python -m venv .venv-console
$py = '.\.venv-console\Scripts\python.exe'
& $py -m pip install -r requirements-console.txt -r requirements-tui.txt
npm ci --prefix webui
npm run build --prefix webui
& $py -B -m apas.console --demo --settings-dir .console.local --open
```

以后可双击 [APAS.cmd](../APAS.cmd) 启动演示，或把一份家园 JSON 拖到它上面。修改前端源码后需重新构建。默认地址为 [127.0.0.1:25560](http://127.0.0.1:25560/)。端口占用时在命令行加 `--port 25561`。关闭网页后服务继续运行，回到终端按 Ctrl+C 结束。

## 用三个前端连接同一服务

只需启动一次后台。保持 `APAS.cmd` 窗口打开，双击 [APAS-TUI.cmd](../APAS-TUI.cmd) 即可连接。也可以另开 PowerShell，从仓库根目录运行以下命令。实例序号从 1 开始。

```powershell
$py = '.\.venv-console\Scripts\python.exe'
& $py -B -m apas.tui --connect 25560 -i 1
```

| 终端按键 | 操作 |
|---|---|
| 1–9 或左右方括号 | 切换实例 |
| 上下键 | 选择地块 |
| E 或 Enter | 打开观测设置 |
| Ctrl+S，随后 Y 或 N | 核对差异，确认或取消保存 |
| D | 查看设备状态和 MuMu 生命周期记录 |
| T | 查看任务计划与最近核验记录。Esc 返回后按 E，在下拉框选择调度总开关或具体任务 |
| B、H | 查看库存与小屋、账号队列。弹窗显示打开时的快照 |
| P、L、R | 切换日志跟随、清屏、刷新数据 |
| Esc、Q | 返回、退出终端。退出不会关闭后台 |

命令行同样连接本机 25560，可加 `--connect 端口`。只用 TUI 和 CLI 时可跳过 npm 安装和构建，改用 `& $py -B -m apas.console --demo --api-only` 启动后台。客户端不启动调度器，也不读取设备。仅部署客户端时 CLI 使用标准库，TUI 另需 requirements-tui.txt。

```powershell
$py = '.\.venv-console\Scripts\python.exe'
& $py -B -m apas.cli status
& $py -B -m apas.cli queue
& $py -B -m apas.cli farm -i 2 --json
& $py -B -m apas.cli stock
& $py -B -m apas.cli settings
& $py -B -m apas.cli set Home.Fields.ShowEmpty=false Home.Inventory.Low=5 --yes
& $py -B -m apas.cli logs --follow
```

加 `--json` 输出结构化数据。farm 的 JSON 保留所有地块及 show_empty，方便独立统计。日志跟随按增量批次输出，Ctrl+C 结束。服务重启或实例列表变更后请重新连接终端。

已有 P0–P3 环境升级到 P4 时，在同一虚拟环境安装更新后的 requirements-console.txt，并重新构建 WebUI。已有偏好文件可继续使用。

### 设置范围

| 路径 | 可选值 | 作用 |
|---|---|---|
| `Home.Fields.ShowEmpty` | true / false | 是否显示无种子地块，不改变统计总数 |
| `Home.Inventory.Order` | original / few / many | 背包顺序、数量升序、数量降序 |
| `Home.Inventory.Low` | 0 / 5 / 10 / 20 | 同物品号的种子合计不超过此数时标记，0 关闭 |
| `Home.Observer.Interval` | 2 / 3 / 5 | 仅指定设备时提供，单位秒，从下一次采样完成后应用 |

三端共用服务端的字段定义、校验和独立的配置版本。版本变化时拒绝旧修改。网页冲突时保留本页草稿，终端需重新打开表单核对。CLI 的 set 会先读取最新版本，如需核对之前读到的版本，可带 `--revision` 指定 settings 返回的版本。任何一项无效，整批修改不保存。

Windows 入口将偏好保存在仓库忽略的 `.console.local`。以模块启动时，省略 `--settings-dir` 表示只保留到服务退出。模拟账号独立保存，所有离线文件共享一套显示偏好，实机按设备序列号的摘要区分。切换设备顺序不换配置，当前不区分同一设备内的不同账号。偏好文件不记录设备名称、序列号、快照或凭据。保存使用本机锁及原子替换，文件已被其他进程改动时请重启服务重新读取。模拟 ALAS 实例仅展示队列，没有可编辑的游戏配置。

## 任务计划

启动演示后进入「任务计划」。点击左侧调度总开关或单项任务，修改右侧表单并确认保存。手机上表单在列表下方。单次文件只展示快照，不产生周期任务。真实设备首次接入默认暂停，需手动启用任务调度。若指定持久化目录，重启时沿用已保存的启用状态。

| 优先级 | 任务 | 核验依据 |
|---|---|---|
| 1 | 家园巡检 HomeCheck | 家园场景、田地和作物记录、背包种子分组 |
| 2 | 作物复查 CropReview | 有效成熟标记、缺水标记和预计完成时间 |
| 3 | 小屋核对 HutReview | 工位、种子队列、待领批次和经验。未知字段不当作零 |

每个实例同一时间只运行一个任务。同时到期时按表中顺序执行。未到期时优先等待最近的时间。日历时间采用 UTC+8。作物复查将游戏服务器给出的剩余秒数换算成本机等待时间，最短 5 秒。倒计时归零却未见成熟标记时记为未确认，不会报告成熟。设备观测每次采样后最多执行一项，实际开始时间还受采样周期影响。连续两份新快照确认作物阶段、完成时间、工位、排队或待领数据变化后，可将对应复查提前，不绕过暂停、禁用或失败退避。

**通过**表示相应状态已核验。调度器不存入种子、不领取产物，不把队列变化当成播种成功，也不把待领清零当成领取凭证。现有实验单次操作仍使用独立入口。

```powershell
$py = '.\.venv-console\Scripts\python.exe'
& $py -B -m apas.cli tasks -i 1
& $py -B -m apas.cli pause -i 1 --yes
& $py -B -m apas.cli set -i 1 CropReview.Scheduler.SuccessInterval=10 HutReview.Scheduler.FailureInterval=2 --yes
& $py -B -m apas.cli resume -i 1 --yes
& $py -B -m apas.cli tasks -i 1 --json
```

- `Plan.Scheduler.Enable` 控制整个实例。暂停后不分派新任务，保留已开始的检查和原有到期时间。设备后台采样继续。恢复后过期任务各执行一次，不补跑所有错过的周期。
- 每项任务的 `Scheduler.Enable` 控制启用，`SuccessInterval` 和 `FailureInterval` 使用固定分钟数。成功后在成功间隔、每日复查时刻和可用的作物目标时间中取最早者。`ServerUpdate` 默认 00:00，是额外复查时刻，并非已核实的游戏日切时间。修改单项配置会重新计算该任务计划。已有失败退避时保留原期限。
- 连续三次失败后仅暂停出错任务。检查「运行状态」和核验记录，排除问题后关闭该任务并保存，再启用并保存。切换全局暂停或只改间隔不会清空失败计数。`Command` 和 `NextRun` 由服务维护，不接受客户端指定。
- 实机加 `--settings-dir .console.local` 可按设备保存到期时间、失败计数和最近 50 条核验摘要，包含物品数量等本机信息。仅在同一目录下实施设备计划互斥。校验失败会拒绝加载，写入失败会停止该实例的调度，请保留原文件排查。未指定目录时只在内存中保存。离线、模拟、实机之间不共享回执。
- 账号槽位和实例任务分开调度。模拟 APAS 驱动在获得槽位后才执行检查，完成后向本机队列报告下次到期时间和配置版本。直接使用 `--serial` 时仅观测已经运行的实例。MuMu 单实例托管有独立的启动和归属检查，尚未接入真实多账号轮换。

## 数据来源

- **模拟演示**。两个星原账号和一个碧蓝航线账号使用模拟驱动，默认共用一个槽位。APAS 演示按任务计划执行，默认成功间隔 1 分钟，模拟 ALAS 作业约 12 秒，模拟交接需约 2 秒。可加 `--slots 2` 或 `--slots 3`。队列随时间变化，合成的家园样例固定。模拟排队状态保存在本次进程独立的临时目录，正常退出时清理。
- **离线快照**。支持 [farm_report](../lab/vulkan_layer/farm_report.py) 使用的单份 farm 对象，也支持含 farm 的观察器快照。文件最大 8 MiB，启动时读取一次。历史序列、命令摘要和操作回执不满足数据要求。所有进度和时间均以这份快照为准。
- **MuMu 生命周期**。双击 [APAS-MuMu.cmd](../APAS-MuMu.cmd)，输入运行中的 Android 15 实例编号。要求游戏已在前台，默认核对本轮场景加载。见[单实例指南](mumu.zh-CN.md)。
- **临时空渲染**。本机 `--mumu` 模式显式加 `--null-render` 时，主机负责准备和恢复环境。WebUI、TUI 和 CLI 显示同一轮的阶段、帧率上限、采样和跳过绘制次数。
- **已有设备观测（`--serial`）**。沿用 [家园实验](../lab/vulkan_layer/FARM.md) 的前置条件，需自行准备已运行、在自己家园前台的空渲染客户端及包含家园读取的适配观察器。普通客户端无此通道。别名仅用于展示，请勿使用真实账号或凭据。

```powershell
$py = '.\.venv-console\Scripts\python.exe'
# 以下两种启动方式任选一种。文件名或序列号由本机操作者指定。
& $py -B -m apas.console --file (Read-Host '家园 JSON 路径') --open

$serial = Read-Host 'ADB 序列号'
& $py -B -m apas.console --adb (Get-Command adb).Source --serial "一号=$serial" --open
```

可重复指定 `--serial` 查看多台独立设备。当前要求序列号和别名各自唯一。后台每台设备单独采样，完成后默认等待 2 秒。读取通过 ADB 临时端口转发查询观察器，沿用原有前台、进程、空渲染、场景和时效检查。同一进程还要核对主线程和递增的快照代次、帧及时间。采样失败或距采样开始超过 8 秒，服务撤下家园数据。查看「运行状态」可区分采样时间、家园服务器时间和控制台心跳。

## 阅读页面

地块按区块、格号排序，格子位置不代表游戏地图坐标。无种子不等于可播种。点击地块查看当前阶段进度、水量和奇波工作标记。成熟时间未知时不预测。成熟、待领、已领取是不同状态。小屋队列保留顺序和重复堆叠，不确定的品名用物品号展示。右上角可切换主题和打开说明。

## 开发接口与边界

- [autoscript/agent](../autoscript/agent/) 独立维护节点容量、资源互斥、唤醒、交接和状态恢复。账号键由 Profile 提供，设备资源由 GameDriver 单独声明。未来单设备多账号需增加设备租用、换号和身份核验，当前保留资源冲突检查。不要让两个服务指向相同的设备和状态目录。
- [ConsoleHub](../autoscript/hub.py) 接收实例列表和可选节点。游戏只提供标识、数据来源和公开快照。队列只分配容量，游戏决定任务。实机不经过模拟账号队列。控制台事件日志保存在内存中，任务核验摘要可独立持久化。
- [HTTP 和 WebSocket](../autoscript/server.py) 只监听本机 IPv4 回环地址。GET 请求使用 `X-Console-Client: 1`，`/api/bootstrap` 返回会话与实例列表，`/api/state/{index}?after=-1` 提供状态。浏览器通过同源 `/api/live/{index}` 订阅 `console.v1` 和会话令牌，每秒接收变化或心跳。`/api/settings/{index}` 读取或保存观测偏好，写入只接受带 `X-Console-Session`、确认标记和对应配置版本的 save 请求。浏览器无法提交文件路径、ADB 参数或任务命令。未实现多用户鉴权，勿公开端口。
- [APAS 观测适配](../apas/observer.py) 仅发布家园字段和必要的运行摘要。原始快照可能包含隐私信息，请勿提交到仓库。代码复用清单见 [UPSTREAM](../webui/UPSTREAM.md)。

## 回归测试

测试额外需要 pytest、httpx2、本机 Chrome 和已构建的 WebUI。按本机规范运行 pytest 时使用用户目录中的隔离启动器。没有该启动器的其他环境可使用 `python -m pytest --import-mode=importlib tests`。浏览器测试使用合成数据与临时端口，可通过 `APAS_BROWSER=msedge` 改用 Edge。

```powershell
& $py -m pip install pytest httpx2
& $py "$HOME\.codex\run-pytest.py" --import-mode=importlib -p no:cacheprovider tests
& $py -B webui/e2e/run.py
```

这些测试不验证真实账号轮换、断电后的游戏进程恢复或长期挂机。
