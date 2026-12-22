# MuMu 空渲染会话（P4.5）

在同一个 MuMu 会话内准备 Vulkan 空渲染环境、启动游戏、核验观察器，按目标进入世界或家园，最后恢复环境。默认的 [MuMu 连接](mumu.zh-CN.md) 和 Windows 快捷方式保持普通模式。只有启动服务的本机命令行可以启用此功能。

**这是实验功能。** 启用后游戏会黑屏，程序会临时切换模拟器 ADB root、写入调试属性、放置 APAS 图形层并冷启动游戏。第三方图形层有崩溃和账号风险。请先确认目标实例、账号、区服和使用许可，避免同时操作模拟器或在该实例中启动其他应用。不能用黑屏判断是否就绪。

## 准备

- 已验证 Windows、MuMu 6.8.21.0、Android 15、国服 1.0.1（2645521）、arm64-v8a。导航仅支持已核验的 1280 × 720 横屏布局和中文页面。登录、更新、选服等须事先完成。
- 按[控制台首次安装](console.zh-CN.md#首次安装)准备 Python 环境。MuMuManager.exe、adb.exe 需在 PATH 内，或用 `--manager`、`--adb` 指定。目标设备须支持 ADB root 和恢复原权限。
- 首次使用须在 APAS 根目录用 Windows Android NDK 23.1.7779620 构建。以下示例假设 `ANDROID_NDK_HOME` 已指向该版本的 NDK 根目录。将 3 换成目标实例编号。

```powershell
$py = '.\.venv-console\Scripts\python.exe'
& $py -B -m apas.null_build --ndk "$env:ANDROID_NDK_HOME"
& $py -B -m apas.mumu --index 3
```

构建使用本仓库的 Vulkan 实验代码，额外开启家园读取与导航控件采样。产物留在本机 `.apas-null.local`，不随仓库分发。主机检查 ELF 架构和固定 SHA-256，再在设备上核对摘要。不接受任意外部图形层。若构建不匹配，请核对工具链和源码。预检只核对模拟器状态，不部署图形层。

## 启动与退出

以下命令分别执行，不能同时占用同一设备。`--null-render` 本身包含临时启动游戏的许可，不与 `--launch-game` 合用。**已有游戏进程时默认拒绝中断**。若确实允许中断且游戏在前台，才追加 `--restart-game`。

```powershell
# 已开机，游戏未运行。单次验证前台、观察器和空渲染，随后清理
& $py -B -m apas.mumu --index 3 --attach --null-render --goal foreground

# 已开机，允许中断原前台游戏。持续观测家园，打开 WebUI
& $py -B -m apas.console --mumu 3 --null-render --restart-game --goal home --fps 12 --settings-dir .console.local --open

# 已开机，允许中断原前台游戏。核验家园并执行已启用且到期的检查，随后清理
& $py -B -m apas.mumu --index 3 --attach --null-render --restart-game --goal home --settings-dir .console.local

# 仅限已关机实例。由 APAS 启动，结束时核实归属再正常关机
& $py -B -m apas.mumu --index 3 --manage --null-render --goal home --settings-dir .console.local
```

| 目标 | 本轮行为 |
|---|---|
| `foreground`（默认） | 核验游戏前台与空渲染，不点击登录 |
| `world` | 核验“开始旅程”并点击一次，等待本轮场景加载和主界面 |
| `home` | 进入世界。需要时点击家园入口并核验进入提示。获得连续有效的家园快照后运行 P3 检查。仅在本轮主动进入家园时尝试导航离开 |

导航核对连续快照、控件、位置、页面、焦点与游戏进程。遇到遮挡、未知确认框或进程变化时，不会反复点击。上述命令均不执行收播。只有通过 [APAS-Farm.cmd 或本机参数 --farm-actions](console.zh-CN.md#家园任务) 授权后，调度器才能领取小屋产物或投种。调度首次默认暂停，暂停不取消启动时指定的导航目标。持续服务可在「任务配置」启用检查，或在另一终端执行 `& $py -B -m apas.cli resume --yes`。使用同一个 `--settings-dir` 才能在下次运行时复用计划。

`--fps` 是 5 至 30 的整数，默认 12，表示上限。主机要求同一 Unity 主线程给出两份新鲜、递增的快照，并核对帧率设置、跳过绘制数和呈现错误。核验后立即清除临时 Vulkan 启动路由。WebUI 的「运行状态」、TUI 的 D 和 `apas.cli status` 显示本轮进度与计数。计数不能代替帧率或资源占用测量。

关闭浏览器或 TUI 不会结束服务。**在服务终端按一次 Ctrl+C，等待清理完成**。主机会核对本轮进程、停止临时游戏、移除本轮文件、清理调试属性并恢复 ADB 身份。外部模拟器保持运行。原先没有游戏则保持游戏关闭，原先中断了前台游戏则重新按普通渲染打开至前台，可能停在标题页，需要自行进入世界。不会复原原来的游戏页面。

## 中断恢复

本机在 `%LOCALAPPDATA%\APAS\lifecycle` 保留设备锁、启动令牌、环境记录和退出回执。若中断后提示存在待恢复记录，先确认没有其他服务占用，原实例已开机且没有被替换，再执行以下命令。

```powershell
& $py -B -m apas.mumu --index 3 --restore-null
```

恢复只处理与实例、令牌、安装及摘要匹配的会话，保留模拟器。若 Android 已重启，只在相同安装、游戏已关闭、两项调试属性均为空时清理本轮文件，保留新启动的 ADB 身份，不重开游戏。若游戏、文件、调试属性或归属无法确认，保留恢复记录和占用，先核实提示。不要手删记录、覆盖其他图形层或用普通 `--reconcile` 跳过环境恢复。

## 验证范围

实机验证了从已启动的外部实例中断前台游戏、空渲染启动、自动进入世界和家园、三项家园检查通过、退出家园并恢复普通渲染。退出后核对了调试属性、临时文件、图形层、ADB 权限及观察器转发。测试使用独立计划，未改动日常调度。托管开机至家园检查再关机的完整链路、异常重启恢复仅做离线测试。未验证长期无人值守或真实多账号轮换。
