# AzurPromiliaAutoScript

《蓝色星原》Android 端单账号家园自动化工具。支持 MuMu 无渲染挂机、田地和库存观测、WebUI 与 TUI 任务调度。

**独立运行无需安装 AutoScriptCore。** 一个 APAS 服务只管理一个游戏会话，按当前家园的任务计划运行。多账号排队、轮换和跨游戏资源分配由 [AutoScriptCore](docs/console.zh-CN.md#作为-autoscriptcore-插件运行) 负责。从核心工作台进入「游戏专属页面」可使用同一套家园任务界面与联合试算，插件模式下种地只预演。

**[家园状态与校准](docs/console.zh-CN.md#家园状态和校准)** 支持在线推算收割、浇水、接续播种和餐桌净消耗，按需校准地块、加工设施和餐桌。联合求解代码已[本地化](apas/vendor/archive/README.md)，需另备校验过的数值表。升级观察器后请按[构建说明](docs/null-render.zh-CN.md#准备)重新构建。

**[家园任务调度](docs/console.zh-CN.md#家园任务)** 支持自选作物与品阶、批量投种、库存保留和整箱收获。脚本核对库存、队列、地块和领取结果，驻守奇波负责田间作业。[金麦限轮模式](docs/auto-farm.zh-CN.md)保留独立入口。

**[家园控制台与命令行](docs/console.zh-CN.md)** · [启动 WebUI](APAS.cmd) · [连接 TUI](APAS-TUI.cmd) · [连接 MuMu](APAS-MuMu.cmd) · [代码来源](webui/UPSTREAM.md)

完成[控制台安装](docs/console.zh-CN.md#首次安装)和[空渲染构建](docs/null-render.zh-CN.md#准备)后，启动 MuMu，关闭游戏。双击 [APAS-Farm.cmd](APAS-Farm.cmd)，输入实例编号，打开「任务配置 → 家园 → 自动种地」。该入口会启动游戏，按已启用的配置实际消耗种子和领取产物。首次使用默认暂停。保持服务窗口打开，双击 [APAS-TUI.cmd](APAS-TUI.cmd) 可接入同一会话。

双击 [APAS.cmd](APAS.cmd) 并输入已运行的 MuMu 编号，即可打开单实例控制台。游戏关闭时也能编辑任务设置，不会自动启动游戏。将家园 JSON 拖到启动器上可离线查看。[APAS-MuMu.cmd](APAS-MuMu.cmd) 只连接普通模式。家园生产可切换手动备料与[星原档案室联合规划](docs/joint.zh-CN.md)，按种子、原料、口粮和设施估算播种及加工方案。联合选种默认仅预演。

在 MuMu 上，实验版 Vulkan 空后端从启动开始跳过游戏绘制和计算提交。国服客户端完成了 **3 次黑屏启动进入世界、5 次大地图往返**。打开地图时，观察器读到 9 条地图文本，关闭后归零。客户端也记录了世界隐藏和恢复事件。

[实测报告与数据](lab/vulkan_layer/null-results-20261220/README.md) · [空后端设计](lab/vulkan_layer/null-results-20261220/design.md) · [离线复算](#离线复算) · [早期研究](RESEARCH.md)

> **验证范围** · 已验证登录、夏露露村待机、地图往返、进出家园、金麦收播及 WebUI / TUI 调度下的普通丰盈玉米批量播种和领取。尚未验证战斗、任意传送、所有作物或长时间无人值守。仓库不含游戏客户端、游戏资源或预编译图形层。

### 家园实验

[家园观察与操作说明](lab/vulkan_layer/FARM.md)记录了如何区分背包种子、小屋排队种子、正在生长的作物和待领产物。实测用游戏内的“存入”和“一键收取”按钮，田间作业由已驻守的奇波完成。默认查询只读，单次操作需明确选择。

## 资源占用

2026-12-20 在 Windows、MuMu Android 15、4 核、1280 × 720 下测试。国服 APK 为 1.0.1（2645521），ARM64 IL2CPP，Unity 2022.3.62f3。下表选取角色静止时的短时采样。

| 模拟器内存 | 模式 | 循环频率 | 游戏 CPU | 游戏 PSS | MuMu 工作集 | MuMu 专用显存 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 8 GiB | [正常绘制](lab/vulkan_layer/null-results-20261220/realstable.jsonl) | 12.01 Hz | 1.09 核 | 2357 MiB | 8706 MiB | 1152 MiB |
| 8 GiB | [空后端](lab/vulkan_layer/null-results-20261220/low10.jsonl) | 9.99 Hz | 0.45 核 | 2497 MiB | 8409 MiB | 158 MiB |
| 4 GiB | [正常绘制](lab/vulkan_layer/null-results-20261220/stable4.jsonl) | 15.00 Hz | 0.68 核 | 1855 MiB | 5246 MiB | 913 MiB |
| 4 GiB | [空后端](lab/vulkan_layer/null-results-20261220/smallstable.jsonl) | 12.01 Hz | 0.57 核 | 1971 MiB | 5039 MiB | 155 MiB |
| 4 GiB | [空后端](lab/vulkan_layer/null-results-20261220/small5.jsonl) | 5.00 Hz | 0.30 核 | 1975 MiB | 5039 MiB | 155 MiB |

- **显存**　两种内存配置下，空后端都明显减少了专用显存占用。图形设备初始化和 Android 桌面仍有开销。
- **CPU 与采样**　4 GiB 空后端从 12 Hz 降到 5 Hz 后，游戏 CPU 从 0.57 核降到 0.30 核。快照平均间隔从 916 ms 变为 999 ms。场景加载时可能更长。
- **内存**　降低模拟器分配量对宿主工作集影响最大。同一内存配置下，空后端没有降低游戏 PSS。PSS 与工作集的统计范围重叠，不能相加。

循环频率按主线程调用 Present 的次数计算。空后端保留内部节拍，Android 图层没有收到新画面。不同窗口的帧率、运行阶段和缓存状态有差异，详见[测量口径与限制](lab/vulkan_layer/null-results-20261220/README.md#实验边界)。

## 离线复算

使用 Python 3.10 或更高版本，在仓库根目录执行。离线测试只用标准库，无需游戏、ADB、Unity 或 GPU。

```sh
python -B -m unittest test_observe test_runtime_views test_unity_objects lab.test_contract lab.render_trial.test_measure lab.vulkan_layer.test_compare_client lab.vulkan_layer.test_compare_null lab.vulkan_layer.test_farm
```

复算 4 GiB、12 Hz 对应的一行数据，再对照同配置下的 5 Hz 记录。

```sh
python -B lab/vulkan_layer/compare_null.py lab/vulkan_layer/null-results-20261220/smallstable.jsonl lab/vulkan_layer/null-results-20261220/small5.jsonl
```

输出中 `loop_hz` 是实际循环频率，`snapshot_ms` 是平均采样间隔，`game_cpu_cores` 是游戏进程占用的逻辑核数。脚本会检查主界面字段、采样代次、时间顺序和绘制计数，遇到过期或不完整的数据会报错。

## 实验路径

| 方向 | 代码与记录 | 能回答的问题 |
| --- | --- | --- |
| Android 外部观测 | [环境](probe.py) · [视图](runtime_views.py) · [事件](observe.py) · [研究记录](RESEARCH.md) | 是否处于前台、图层是否刷新、哪些页面发生了切换 |
| 静态对象 | [APK 解析](unity_objects.py) | 启动场景序列化了哪些对象与组件 |
| 自有 Unity 样例 | [ARM64 基线](lab/README.md) · [绘制对照](lab/render_trial/README.md) | 文字、遮挡、禁用与对象重建能否独立核对 |
| 运行时观察器 | [正常渲染](lab/vulkan_layer/README.md) | 正式客户端能否读到活动 UI、血量与任务文本 |
| 限时跳过绘制 | [同进程对照](lab/vulkan_layer/results-20261220/README.md) | 保留真实交换链时能否暂停和恢复绘制 |
| Vulkan 空后端 | [设计](lab/vulkan_layer/null-results-20261220/design.md) · [复算脚本](lab/vulkan_layer/compare_null.py) | 从启动就不提交场景绘制时，状态和资源占用如何变化 |

默认观察器透传绘制。限时跳过绘制和空后端是两个独立的实验构建。空后端需要重启客户端才能恢复正常画面。

## 外部观测工具

以下示例使用 PowerShell。先自行启动并连接测试设备，确认游戏已在前台。将 `$serial` 设为 `adb devices` 列出的目标设备序列号。

```powershell
$adb = (Get-Command adb -ErrorAction Stop).Source
& $adb devices
$serial = Read-Host '输入目标设备序列号'
python -B probe.py --adb $adb --serial $serial
python -B runtime_views.py --adb $adb --serial $serial
python -B observe.py --adb $adb --serial $serial --watch 30
python -B observe.py --adb $adb --serial $serial --history
```

上述命令不启动游戏、不发送输入、不保存原始日志或界面树。`--watch` 只读取监听开始后的事件，`--history` 独立汇总历史日志。标签过期或为空都不能证明屏幕上没有弹窗。

静态场景检查和 `probe.py --build` 另需 UnityPy（实测 1.25.4），仅验证过单 `base.apk` 布局。

```powershell
python -B unity_objects.py --adb $adb --serial $serial
```

## 使用边界

本项目与游戏开发商、发行商无关联。请仅在有权测试的环境中使用。运行时实验涉及临时 root 和第三方图形层，可能造成崩溃、兼容性问题或账号风险。空后端只覆盖本次播放器使用的部分 Vulkan 接口，依赖 GPU 读回的逻辑可能失效。

原始快照可能包含账号标识和界面文字。公开实验记录前请检查并移除个人信息、设备标识和凭据。

## 许可证

AzurPromiliaAutoScript 的原创代码采用 [GNU General Public License 第 3 版](LICENSE)（`GPL-3.0-only`）发布。本许可不涵盖游戏客户端、游戏资源或第三方组件。
