# APAS 家园控制台

APAS 独立运行无需安装 Core，也可以作为 [AutoScriptCore 插件](#作为-autoscriptcore-插件运行)使用。插件模式只预演种地。SDK v2 由宿主渲染结构化页面，v1 保留专属页面。

同一后台支持 WebUI、终端和 CLI。调度、配置和运行记录按模拟器实例隔离。[普通连接](mumu.zh-CN.md)仅观测状态。[空渲染会话](null-render.zh-CN.md)可按目标导航。额外启用本机收播权限后，调度器可通过游戏原有按钮领取和投种。网页和设置文件不能请求启动模拟器、关机或切换账号。

## 首次安装

使用 Python 3.12 和 Node.js 24，在 APAS 仓库根目录执行。WebUI 依赖与游戏实验分开安装。

```powershell
python -m venv .venv-console
$py = '.\.venv-console\Scripts\python.exe'
& $py -m pip install -r requirements-console.txt -r requirements-tui.txt
npm ci --prefix webui
npm run build --prefix webui
& $py -B -m apas.console --watch-mumu 3 --settings-dir .console.local --open
```

示例中的 3 是 MuMu 实例编号。双击 [APAS.cmd](../APAS.cmd)，输入已启动的 MuMu 编号，即可连接单个实例。游戏关闭时仍可配置任务，控制台不会启动游戏。也可把一份家园 JSON 拖到它上面离线查看。修改前端源码后需重新构建。默认地址为 [127.0.0.1:25560](http://127.0.0.1:25560/)。端口占用时在命令行加 `--port 25561`。关闭网页后服务继续运行，回到终端按 Ctrl+C 结束。

## 作为 AutoScriptCore 插件运行

### SDK v2.0.0 共享工作台

在已配置的 AutoScriptCore 宿主使用 `--demo --sdk-v2 apas` 选择 [v2 入口](../apas/core_plugin_v2.py)。游戏 ID 仍为 `apas`。去掉 `--sdk-v2 apas` 恢复 v1。v2 不需要构建 APAS 网页，不挂载专属服务、终端或控制回调。宿主负责页面渲染、设备生命周期和队列操作。

| 页面 | 数据与操作 |
| --- | --- |
| `home` | 按区块和格号查看地块、成熟标记、浇水、驻守、排队和待领。隐藏空地不会改变资源卡总数。 |
| `inventory` | 显示各堆种子，按物品号合计后标记低库存。生产库存、科技和设施只展示已观测数据。 |
| `planner` | 刷新只读当前条件和手动估算。显式试算使用同一配置版本上的草稿，返回预计售额、下一批种子、加工批次、建议销售和口粮需求。预计售额包含已有库存价值。 |
| `device` | 查看稳定的设备别名、数据来源、快照时间、观测状态及可用权限。静态样本不随时间更新。 |

共享宿主只使用本地已校验的[规划资源](joint.zh-CN.md#安装与数据)，需要 Node.js 22.13 以上及 `.apas-joint.local` 中的四份校验过的本地数据。宿主不会下载文件或请求行情。缺资源、设备快照过期、缺少生产数据或选择今日行情时，试算返回带原因的 `unavailable` 页面。定时任务选择联合模式时仅提示手动试算。独立版也只读取本地求解代码和数据表，今日行情需在独立版显式选择。

观测模式可以试算，没有保存和控制回调。托管家园实例按设备绑定和宿主账号独立保存 v2 设置与任务记录，首次使用默认暂停，不读取独立收播会话的开关。宿主账号是配置标识，无法识别游戏内临时换号。仅托管前台时没有家园配置或试算入口。v2 各模式均不能通过表单授权收播。

#### 独立离线验收

使用冻结标签 `host-sdk-v2.0.0`（`3078780`）和已配置的共享 Python，在 APAS 根目录执行。下面按本机工作树布局填写。公共脚本从 Core 的 `AutoScript.python.local` 读取解释器。

```powershell
pwsh -File D:\projects\AutoScriptCore\tools\test-plugin-v2.ps1 -Game apas -ClientRoot .
pwsh -NoProfile -Command {
    $core = 'D:\projects\AutoScriptCore'
    $py = '..\.venv\Scripts\python.exe'
    $env:PYTHONPATH = "$core;$PWD"
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
    $env:PYTEST_ADDOPTS = ''
    $env:PYTHONUTF8 = '1'
    & $py "$HOME\.codex\run-pytest.py" -q -p no:cacheprovider --import-mode=importlib
    exit $LASTEXITCODE
}
```

需要同时确认 `tests/test_core_plugin_v2.py` 的两项真实求解测试已执行。缺少本地缓存时这两项跳过，公共契约仍可验收降级路径。固定空田样本在默认 8 小时、批量 3 颗时应得到预计售额 13,875 币、下一批普通金麦 3 颗。测试只使用合成数据。

### API v1 兼容入口

[内置插件入口](../apas/core_plugin.py) 导出 API v1 的 `plugin`，由宿主按 `apas` 注册。核心管理共享槽位、实例切换和公共页面。APAS 负责家园数据、参数校验、调度与专属前端。宿主挂载 `/apas/` 时，专属页使用自己的接口、会话和 WebSocket，并复用公共工作台的实例、任务计划和设置版本。

全新安装时，将两个仓库放在同一父目录。到 AutoScriptCore 目录执行 `pwsh -File tools/setup-local.ps1 -Games apas -NativeWeb`，再启动 `AutoScript.cmd --demo --open`。同时接入 ALAS 时按宿主文档安装两款游戏。公共工作台可独立显示任务和编辑设置，联合试算还需 Node 和已构建的专属网页。

1. 在本机总览选星原实例，可以在「任务配置」设定自动种地与家园生产。
2. 通过「游戏专属页面」进入同一实例，在「家园生产」切换到联合规划并试算。移动端通过左上角菜单选择任务，点击「总览」返回宿主。
3. 独立服务与宿主各自启动时使用不同会话。连接宿主的专属 CLI 可用 `python -m apas.cli --shared --connect 25570 tasks`。核心托管的实例不会实际投种或领箱。实机收播仍需单独运行下文的授权入口。

### 单账号任务和宿主调度

- 独立服务只连接一个游戏会话。任务计划负责当前家园的校准、收播、生产、重试和下次执行时间。等待任务到期时保持当前会话。
- 宿主使用插件返回的忙闲状态、下次执行时间和退出结果安排账号。修改家园任务总开关不会主动唤醒、暂停或轮换宿主账号。请在 Core 中选择实例、查看排队情况或调整账号状态。
- WebUI 和 TUI 只显示当前家园。CLI 的 `pause` 和 `resume` 只修改家园任务总开关。旧的 `queue` 命令已移除，家园状态接口只返回选中实例，不再包含 `nodes` 字段。Core 的账号状态由宿主 `/api/overview` 提供。
- 设备命令和 ADB 工具可使用已安装的 Core 库，缺少该库时使用本地实现。两种启动方式共用同一套 [MuMu 会话锁和恢复记录](mumu.zh-CN.md#归属和恢复)。不要让两个服务同时管理同一设备。

## 用三个前端连接同一服务

只需启动一次后台。保持 `APAS.cmd` 窗口打开，双击 [APAS-TUI.cmd](../APAS-TUI.cmd) 即可连接。也可以另开 PowerShell，从仓库根目录运行以下命令。独立服务只显示当前设备。

```powershell
$py = '.\.venv-console\Scripts\python.exe'
& $py -B -m apas.tui --connect 25560
```

| 终端按键 | 操作 |
|---|---|
| 上下键 | 选择地块 |
| E 或 Enter | 打开共享设置，在顶部选择任务 |
| T 后按 F / P / E | 自动种地 / 家园生产 / 调度总开关 |
| Ctrl+S，随后 Y 或 N | 核对差异，确认或取消保存 |
| D | 查看设备状态和 MuMu 生命周期记录 |
| T | 查看任务计划与最近核验记录。Esc 返回后按 E，在下拉框选择调度总开关或具体任务 |
| B | 查看库存与小屋。弹窗显示打开时的快照 |
| P、L、R | 切换日志跟随、清屏、刷新数据 |
| Esc、Q | 返回、退出终端。退出不会关闭后台 |

命令行同样连接本机 25560，可加 `--connect 端口`。只用 TUI 和 CLI 时可跳过 npm 安装和构建，改用 `& $py -B -m apas.console --watch-mumu 3 --api-only` 启动后台。客户端不启动调度器，也不读取设备。仅部署客户端时 CLI 使用标准库，TUI 另需 requirements-tui.txt。

```powershell
$py = '.\.venv-console\Scripts\python.exe'
& $py -B -m apas.cli status
& $py -B -m apas.cli tasks
& $py -B -m apas.cli farm --json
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

Windows 入口将偏好保存在仓库忽略的 `.console.local`。以模块启动时，省略 `--settings-dir` 表示只保留到服务退出。所有离线文件共享一套显示偏好，实机按设备序列号的摘要区分。当前不区分同一设备内的不同账号。偏好文件不记录设备名称、序列号、快照或凭据。保存使用本机锁及原子替换，文件已被其他进程改动时请重启服务重新读取。

## 家园任务

已安装控制台、构建 [MuMu 空渲染层](null-render.zh-CN.md#准备)后，打开指定实例，确保游戏已登录且已关闭。双击 [APAS-Farm.cmd](../APAS-Farm.cmd) 输入编号，或在仓库目录运行以下命令。图形层会让客户端黑屏。适配布局为国服中文 1280 × 720。

```powershell
$py = '.\.venv-console\Scripts\python.exe'
& $py -B -m apas.console --mumu 3 --null-render --goal home --farm-actions --settings-dir .farm-console.local --open
```

1. 打开「任务配置 → 家园 → 自动种地」。手动策略选择种子与品阶，填写每批上限和库存保留。背包有 10 颗、每批 3 颗、保留 8 颗时，最多投 2 颗。只投所选品阶，不购买或跨品阶替换。
2. 需要收菜时打开「领取收获箱」。此选项会领取整箱，包括其他作物的产物。关闭后若箱中有待领物，暂停投种。检查三个工位均有驻守，确认入口无弹窗。
3. 打开任务顶部的启用开关并确认保存，再点击调度器内的「启动调度」。两个开关首次默认关闭。实机会话的开关会随配置保存，再次用同一目录启动将沿用上次授权的设置。同一模拟器内的角色切换不能自动识别，换号请换配置目录。
4. TUI 用同一服务，按 T 后按 F 打开种地，P 打开生产，E 进入总开关。Ctrl+S 核对后按 Y 保存。CLI 可用 `apas.cli tasks` 查询核验记录。关闭网页或退出 TUI 不会停止服务。暂停调度后等待当前操作结算，再按一次 Ctrl+C 退出服务。

只想检查计划时使用演示或不加 `--farm-actions`。此时自动种地只做计算。游戏内驻守奇波仍可能自行返种、播种或收割，保留量仅约束 APAS 从背包存入的数量。

### 策略和调度

- 支持 2 × 2 单季种子。按物品号核对库存，再按配置、品阶、仓库卡片标题与弹窗数字确认。库存、候选地块和批量上限三者取最小值。批量范围 1–12，保留范围 0–999999。仓库已有队列、同种作物仍在田里或有工位缺人时不会追加。背包滚动后无法唯一匹配时停止。
- 每次调度只处理一批，结果会分别报告实际已播和仍在排队的颗数。下一次由调度器按间隔、预计成熟和每日检查时间决定。程序不占住整个生长周期。实机提交未确认时立即暂停该项，核对现场后关闭并保存，再启用。不要根据队列已空重复提交。
- 「家园生产」支持手动备料与[联合规划](joint.zh-CN.md)。手动模式扣除在田和已排队作物。联合模式直接使用星原档案室求解器，在 WebUI 可先按草稿试算，再决定是否保存。两种模式都不会下单或出售。
- 「自动种地」可使用家园生产中保存的联合条件，不依赖生产任务启用。默认只预演，另开「执行联合选种」并启用实机收播、任务和调度才可投种或领取。没有可行方案时不会回退到手动种子。每轮最多一批，领箱后重新规划。

### 调度实测范围

2026-12-21 在国服 Android 正式客户端、MuMu 3 号、12 Hz 空渲染下，用 WebUI 配置普通丰盈玉米，再从 TUI 核对参数并开启总调度。库存 10 颗，每批上限 3，保留 8，实际存入 2 颗。队列先后为 2、1、0，两块地分别出现目标作物并浇满水。成熟后收获箱分两次增加到 10 份，游戏自动返种 1 颗，调度器领取了 10 份产物和 66 点家园经验，背包仍保留 8 颗。

实测中途暂停并人工重开了一次服务，验证了设置与任务记录接续。这个结果不代表整段运行未中断。第二屏确认过普通脆心红萝的数量卡，未投种。其他品种和 12 颗上限尚未全部实机验证。

## 任务计划

有调度计划的实例默认打开「运行总览」。独立版左侧直接列出状态校准、自动种地和家园生产。调度器下方的队列只显示已启用任务，按运行中、待执行、等待中排列，组内沿用后台顺序。点击队列条目或目录项修改设置，确认保存后生效。点击返回箭头切回运行日志和核验记录。手机端从左上角打开任务配置，点击「任务队列」展开已启用任务。单次文件只展示快照，不产生周期任务。真实设备首次接入默认暂停，需手动启用任务调度。若指定持久化目录，重启时沿用已保存的启用状态。

| 优先级 | 任务 | 核验依据 |
|---|---|---|
| 1 | 状态校准 HomeCheck | 合并农田、小屋、工位、加工和餐桌检查。默认开启，最长间隔 60 分钟 |
| 2 | 自动种地 AutoFarm | 默认关闭，新配置优先联合规划。实机授权和投种前复核照旧 |
| 3 | 家园生产 HomeProduction | 默认关闭，联合试算或手动备料，不下单 |

### 家园状态和校准

在已核验的独立 MuMu 会话里，打开「家园状态」查看地块、农务驻守、加工设施、餐桌和预计作业。点击「立即校准」或各区域的校准按钮，观察器会在下一轮读取时更新对应基准。各项使用独立时间。当前观察器一次返回完整家园包，局部校准只采用选中的部分，不点击游戏控件。上次实测详情可核对原始地块阶段和小屋堆叠。关闭自动校准后仍可手动校准。

- 在线期间用单调时钟推进服务端剩余时间。假设奇波持续工作，按队首种子和区块、格号顺序分配可用田地。作业耗时按零估计，预计时间属于理想条件。无驻守时不推算对应操作，队首不匹配时不跳过。不模拟随机返种、天赋、收获箱容量或人工改动。倒计时为零但未确认成熟时等待复核。
- 新播种按星原档案室的分段生长公式计算，使用已观测的两项农具改良。收获估计不会增加实测背包。校准时对比预测地块、队列和设施变化，用实测重新建立基准。单次最多推演一小时、2048 个事件。
- 饱食消耗按工种表折算为每个实际工作小时的基准点数。个体饱食度没有观测依据。餐桌在相隔至少 30 秒且下降的读数间估计净消耗，补充食物、读数缺失或更换会话后重置。设施只显示已观测到的驻守、排队数和状态，缺少订单进度时不估算完工时间。
- `--watch-mumu` 与独立 MuMu 家园会话在校准之间仍检查进程，按预计成熟、活跃队列、耗粮及任务到期提前取样。没有可靠进程心跳的 `--serial` 保留原采样方式。停止调度不会停止被动观测。心跳中断后撤下预测，不跨会话累计。离线文件只显示原有数据，不随电脑时钟推进。
- 实测快照满 8 秒后不再用于执行。心跳有效且基准未过期时，仍可用上次实测库存做只读试算。实际操作维持单独授权和最新状态核验。旧配置保留策略和开关，旧巡检回执归并到校准历史。Core 插件继续兼容原任务协议。

**通过**表示本次检查或操作已核验，包含无需追加的正常等待。请查看回执详情区分预演、排队、播种和领取。金麦限轮任务仍可通过[独立命令](auto-farm.zh-CN.md)运行，不能与服务同时占用同一台模拟器。

```powershell
$py = '.\.venv-console\Scripts\python.exe'
& $py -B -m apas.cli tasks -i 1
& $py -B -m apas.cli pause -i 1 --yes
& $py -B -m apas.cli set -i 1 HomeCheck.Scheduler.SuccessInterval=10 HomeCheck.Scope.production=true --yes
& $py -B -m apas.cli resume -i 1 --yes
& $py -B -m apas.cli tasks -i 1 --json
```

- `Plan.Scheduler.Enable` 控制整个实例。暂停后不分派新任务，保留已开始的检查和原有到期时间。设备后台采样继续。恢复后过期任务各执行一次，不补跑所有错过的周期。
- 每项任务的 `Scheduler.Enable` 控制启用，`SuccessInterval` 和 `FailureInterval` 使用固定分钟数。成功后在成功间隔、每日复查时刻和可用的作物目标时间中取最早者。`ServerUpdate` 默认 00:00，是额外复查时刻，并非已核实的游戏日切时间。修改单项配置会重新计算该任务计划。已有失败退避时保留原期限。
- 连续三次失败后仅暂停出错任务。检查「运行状态」和核验记录，排除问题后关闭该任务并保存，再启用并保存。切换全局暂停或只改间隔不会清空失败计数。`Command` 和 `NextRun` 由服务维护，不接受客户端指定。
- 实机加 `--settings-dir .console.local` 可按设备保存到期时间、失败计数和最近 50 条核验摘要，包含物品数量等本机信息。仅在同一目录下实施设备计划互斥。校验失败会拒绝加载，写入失败会停止该实例的调度，请保留原文件排查。未指定目录时只在内存中保存。离线与实机不共享回执。
- 独立服务只运行一个 APAS 实例，任务队列仅包含当前家园的任务。账号切换、跨游戏联调和共享槽位由 AutoScriptCore 负责。

## 数据来源

- **单实例观测（`--watch-mumu`）**。核对已运行的 MuMu 进程、端口和 ADB 状态。支持在游戏关闭时查看并编辑设置，未取得有效家园快照时不分派任务。该入口不会启动游戏、导航进家园或授权收播。家园数据仍需已适配的观察器。模拟器重启后请重新连接。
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

独立版只接受一个 `--serial`。每次采样完成后默认等待 2 秒。读取通过 ADB 临时端口转发查询观察器，沿用原有前台、进程、空渲染、场景和时效检查。同一进程还要核对主线程和递增的快照代次、帧及时间。采样失败或距采样开始超过 8 秒，服务撤下家园数据。查看「运行状态」可区分采样时间、家园服务器时间和控制台心跳。

## 阅读页面

地块按区块、格号排序，格子位置不代表游戏地图坐标。无种子不等于可播种。点击地块查看当前阶段进度、水量和奇波工作标记。成熟时间未知时不预测。成熟、待领、已领取是不同状态。小屋队列保留顺序和重复堆叠，不确定的品名用物品号展示。右上角可切换主题和打开说明。

## 开发接口与边界

- [SessionGuard](../apas/lifecycle.py) 负责设备互斥和未完成会话的恢复。[MuMu 驱动](../apas/mumu.py) 核对设备身份与本轮回执。[宿主适配器](../apas/shared.py) 向 Core 报告执行状态和安全退出结果。
- [ConsoleHub](../autoscript/hub.py) 在独立模式下对外提供一个家园实例。控制台事件日志保存在内存中，任务核验摘要可独立持久化。
- [HTTP 和 WebSocket](../autoscript/server.py) 只监听本机 IPv4 回环地址。GET 请求使用 `X-Console-Client: 1`，`/api/bootstrap` 返回会话与实例列表，`/api/state/{index}?after=-1` 提供状态。浏览器通过同源 `/api/live/{index}` 订阅 `console.v1` 和会话令牌，每秒接收变化或心跳。`/api/settings/{index}` 读取或保存观测偏好，写入需要 `X-Console-Session`、确认标记和当前配置版本。独立模式的 `calibrate_all`、`calibrate_planting`、`calibrate_production` 和 `calibrate_food` 只允许空变更列表，不能保存设置或触发游戏输入。浏览器无法提交文件路径、ADB 参数或任务命令。未实现多用户鉴权，勿公开端口。
- [APAS 观测适配](../apas/observer.py) 仅发布家园字段和必要的运行摘要。原始快照可能包含隐私信息，请勿提交到仓库。代码复用清单见 [UPSTREAM](../webui/UPSTREAM.md)。

## 回归测试

测试额外需要 pytest、httpx2、本机 Chrome 和已构建的 WebUI。按本机规范运行 pytest 时使用用户目录中的隔离启动器。没有该启动器的其他环境可使用 `python -m pytest --import-mode=importlib tests`。浏览器测试使用合成数据与临时端口，可通过 `APAS_BROWSER=msedge` 改用 Edge。

```powershell
& $py -m pip install pytest httpx2
& $py "$HOME\.codex\run-pytest.py" --import-mode=importlib -p no:cacheprovider tests
& $py -B webui/e2e/run.py
```

无 Core 时自动跳过宿主专用测试。安装 Core 并提供宿主模块后，可验证插件交接。测试使用模拟设备，不覆盖真实断电恢复或长期挂机。
