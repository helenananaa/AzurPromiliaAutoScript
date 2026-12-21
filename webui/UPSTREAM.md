# 控制台来源和维护边界

本地统一控制台分支已把下列队列、设备选择和命令执行器的历史副本替换为 AutoScriptCore 0.1.0 的兼容导入。旧导入路径仍然有效。依赖哈希见 [requirements-core.txt](../requirements-core.txt)。使用三个同级工作树时，先从 AutoScriptCore 执行 `pwsh -File tools/setup-local.ps1`，再启动 `AutoScript.cmd`。统一宿主在 `/apas/` 挂载这里的前端，独立模式仍可单独启动。

[共享 MuMu 适配](../apas/shared.py)使用原有的单轮生命周期和回执核验，每次获准启动后创建新会话。主机命令行逐个授权编号，观测设置接口不能授予启动或关机权限。以下内容记录首次提取时的来源。

2026-12-21 从 [helenananaa/AzurLaneAutoScript-Headless](https://github.com/helenananaa/AzurLaneAutoScript-Headless) 的本地分支 `codex/alas-agent-queue` 提取，基准为 `d6210e328e38efa72bdffdedce27518ef10285c2`。此提交在本地工作树核对，未假定已推送。保留各贡献者版权，许可文本见 [GPL v3](../LICENSE)。

| APAS 路径 | 基准路径和变更 |
| --- | --- |
| `autoscript/agent/{__init__,model,node,state,runtime,demo}.py` | `python/alas_headless/agent/` 同名文件，原样保留。包括原版日志格式和状态版本标识，仅在独立目录使用。 |
| `tests/test_agent_queue.py` | 原版同名测试，调整导入路径。 |
| `autoscript/hub.py` | 依据 `python/alas_headless/console/{hub,agent}.py` 的会话、队列视图、日志游标设计改写。去掉游戏运行包依赖和游戏写操作。 |
| `autoscript/server.py` | 从 `python/alas_headless/webui/server.py` 提取本机访问限制、HTTP、WebSocket 和静态资源服务。适配观测协议、心跳和数据变化识别。 |
| `webui/src/components/{InstanceTabs,SegmentedControl,Dialog}.tsx`、`components/log-panel/buffer.ts`、`styles/modern-palette.css` | 沿用同名文件。 |
| `webui/src/{main.tsx,api/session.ts,api/types.ts,api/client.ts}` | 沿用路由、主题、重连、日志合并和会话设计，修改为观测数据模型，掉线后撤下旧视图。 |
| `webui/{vite.config.ts,tsconfig.json,package*.json}`、`webui/e2e/run.py` | 沿用构建配置，调整包名、依赖和本机浏览器测试入口。 |

其中 InstanceTabs、SegmentedControl、buffer 和 modern-palette 源于 [wess09/AzurPilot 前端](https://github.com/wess09/AzurPilot/tree/c8ddc0c6f06b55f054742f5deb782e45a4aec0ea/frontend)，保留上游头注及贡献者版权，适用 GPL v3。未引入游戏素材、账号存储、上游任务或真实 ALAS 启动器。各 Python 与 npm 依赖按各自许可使用。

更新时先对照固定基准的原始文件，再移植选定改动并重跑两套队列和浏览器回归。禁止自动跟踪另一个工作树的未提交内容。两个项目各自构建，APAS 运行时无需 ALAS 源码、账号配置或服务。

## P2 终端和共享设置

同一基准提交，2026-12-21 提取和修改。沿用 [AzurPilot](https://github.com/wess09/AzurPilot/tree/c8ddc0c6f06b55f054742f5deb782e45a4aec0ea/module/tui) 与 ALAS Headless 贡献者版权和 GPL v3 许可。

- `apas/tui/` 取自 `python/alas_headless/tui/`。保留 dialogs、主题、Sidebar、LogView、ConfigModal、TaskTable 和 Textual 主界面交互。移除生命周期按钮，将任务表改为地块表，接入观测会话和配置。
- `autoscript/{client,files,settings}.py` 源自 `python/alas_headless/console/` 的同名文件。沿用本机 HTTP 客户端、严格 JSON 读取、Schema / Document 表单和整批校验。APAS 字段单独声明。复用 agent/state.py 的锁和原子写入。server.py 提取原版有界请求解析和会话检查，只保留保存偏好的操作。
- `webui/src/pages/TaskConfig.tsx`、`components/FieldInput.tsx`、三层 Switch、`lib/utils.ts`、`app/htmlText.ts` 源于基准 WebUI 同名文件。settings.css 提取其 pages.css 与 console.css 的部分规则。保留草稿拦截和冲突提示，改为观测偏好确认。依赖锁与原版相同，仅调整根包名称。

## P3 实例任务调度

2026-12-21。调度参考本地 [AzurLaneAutoScript](https://github.com/LmeSzinc/AzurLaneAutoScript) 固定提交 `81ccf63b4540f00241628c82a58c02c7a2bb11af`，对应上述 Headless 基准的 `integration/alas/upstream-lock.json`。原作者保留版权，采用 GPL v3。

- `autoscript/scheduler_contract.py` 从 Headless 的 `python/alas_headless/alas_scheduler_contract.py` 提取六字段检查，去除全局囤积时间和游戏运行时依赖，只接收固定整分钟间隔。
- `autoscript/scheduler.py` 依据原版 `module/config/config.py` 的 get_next_task、task_delay、task_call 和 `alas.py` 的循环重写。固定任务注册顺序替代游戏专属过滤器。使用整秒到期、UTC+8 和零囤积时间。只提前调用已启用的任务。连续失败三次后仅隔离该任务。沿用 Headless 本机锁和原子文件写入。
- `apas/tasks.py`、`apas/preferences.py` 定义本游戏的核验和配置。模拟驱动复用 Headless 的 ExampleGame、Observation 和 LocalAgent，队列核心六个文件未改动。
- `webui/src/components/TaskQueue.tsx` 来自同名 Headless 组件，保留 AzurPilot 原始头注，增加禁用与失败状态，链接到 APAS 分项表单。网页与 Textual 沿用 P2 表单和版本校验。

本地对照使用固定提交的 Function、Filter、deep_get、get_next_task，指定 APAS 三项优先级，枚举 8 种启用组合与每项 5 种时间偏移。以到期整秒后 1 微秒作为原版比较时刻，1,000 组待执行和等待顺序一致。仅对照选择顺序，不代表复现了全部 ALAS 任务、故障恢复或游戏行为。

## P4 设备与生命周期

2026-12-21，仍基于 Headless 本地提交 `d6210e328e38efa72bdffdedce27518ef10285c2`。在 APAS 内独立构建。

- 原样保留 `python/alas_headless/runtime_command.py` 和 `adb_device.py` 到 `autoscript/`。对应测试只改导入。MuMu 使用同步命令接口，不调用后台进程终止功能。
- `autoscript/attached_adb.py` 从 `runtime_backend_adb.py` 提取 ADB 身份检查、精确参数列表、等待和 Android 包管理器核验。未引入 ANGLE 路由、强制停止游戏、ALAS 观察器或容器控制。
- `apas/mumu.py` 依据 `agent/alas.py` 的资源绑定、启动令牌、归属、协作退出和终态回执设计，接入既有 LocalAgent、Journal、lease 和 drain。使用同进程工作线程，独立实现 Windows MuMu 的核验和退出。设备证据、Unity 事件与家园快照由本项目提供。
- MuMu、ADB、游戏和运行数据均由用户在本机提供。本仓库不分发第三方模拟器程序或游戏资产。

## P4.5 空渲染环境

沿用 P4 的固定提交、命令执行器、ADB 连接、设备锁、LocalAgent 与原子状态写入。参考 Headless 的 `runtime_backend_adb.py` 中图形设置准备、回读、冷启动、恢复及观察器就绪检查，以及 `runtime_backend_redroid_wsl.py` 的 `_observer_progress`。未加载 ALAS 工作目录或使用其设备和配置。

ALAS 的 ANGLE 设置和观察器协议不适用于本项目。由 APAS 的 `null_runtime.py` 处理 MuMu 内 Vulkan 调试层的部署与清理，`null_observer.py` 检查本项目观察器的快照进度，`null_navigation.py` 使用本项目已有的页面证据和前台输入。构建输入在 `lab/vulkan_layer`，不分发编译产物。
