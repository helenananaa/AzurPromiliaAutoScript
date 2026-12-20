# Vulkan 跳过绘制与状态读取 · 2026-12-20

**在自有 Unity 样例上，保留 Present 并跳过绘制可以同时维持主循环和现有观察器。** 三轮成功实验中，按钮像素变成相机清屏色，按钮逻辑、协程、场景切换和对象读取持续工作。三次都能恢复绘制。正式客户端只在[正常渲染时](../vulkan_layer/README.md)有读取记录。本次没有向正式游戏加载试验插件或发送游戏输入。

## 为什么保留 Present

[ALAS 的 ANGLE NULL 后端](https://github.com/helenananaa/AzurLaneAutoScript-Headless/blob/570eb74f75bcd3817aa1a3d5063cc952df469bd3/docs/architecture.md)保留交换与节拍，用空实现处理绘制，并给 GPU 读回提供确定的结果。蓝色星原的本地构建使用 Vulkan。[Vulkan 规范](https://docs.vulkan.org/refpages/latest/refpages/source/vkQueuePresentKHR.html)把呈现和实际绘制分开，呈现仍需处理同步和交换链。[现有观察器](../vulkan_layer/observer_layer.cpp)每 30 次 Present 在 UnityMain 上采样，停掉这个回调会丢掉采样时机。

本实验在自有样例中使用 [Unity 原生插件接口](https://docs.unity3d.com/2022.3/Documentation/Manual/NativePluginInterface.html)。[trial.cpp](trial.cpp)只在中间阶段跳过四个入口：vkCmdDraw、vkCmdDrawIndexed、vkCmdDrawIndirect、vkCmdDrawIndexedIndirect。保留清屏、资源操作、计算、提交、同步和呈现。未覆盖扩展绘制命令或已录制的其他命令缓冲区。它仍使用真实 Vulkan 设备，不能据此断言 GPU 空闲。

## 实测

MuMu 3 号，Android 15，x86_64 宿主，ARM64 IL2CPP，Unity 2022.3.62f3，1280 × 720，单线程渲染。包名为 io.local.apas.contract。两次使用同一份 APK，SHA-256 为 `E4EA83C13331143E135B7CE5DEF461DE0EB5A597B3A1F1541F1BBDC48D91108A`。

先正常绘制 5 秒，再跳过约 12 秒，最后正常绘制 5 秒。下表只比较每阶段首次像素刷新后的稳定区间，计数取区间末值减初值。挂钟时间来自样例。相机清屏色为 #0C192C，读回位置在按钮左侧实色区域。每 10 次帧末读一次像素。

| 记录 | 阶段 | 秒 | 逻辑帧 / Present | FixedUpdate | 跳过 / 观察到的绘制调用 | 像素 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| [第 2 轮](run2.jsonl) | 正常 | 3.999 | 60 / 60 | 200 | 0 / 180 | #107777 |
| | 跳过 | 11.734 | 176 / 176 | 587 | 573 / 573 | #0C192C |
| | 恢复 | 4.000 | 60 / 60 | 200 | 0 / 180 | #107777 |
| [第 3 轮](run3.jsonl) | 正常 | 4.017 | 71 / 71 | 203 | 0 / 213 | #107777 |
| | 跳过 | 11.483 | 187 / 187 | 575 | 606 / 606 | #0C192C |
| | 恢复 | 4.550 | 136 / 136 | 235 | 0 / 408 | #107777 |
| [第 4 轮，独立重建](run4.jsonl) | 正常 | 4.266 | 64 / 64 | 214 | 0 / 192 | #107777 |
| | 跳过 | 11.733 | 176 / 176 | 587 | 573 / 573 | #0C192C |
| | 恢复 | 4.333 | 65 / 65 | 217 | 0 / 195 | #107777 |

第 1 轮仅注册到了四个绘制入口，未得到 Present，标志位为 15。保护条件阻止了跳过绘制，验收失败。随后在 Unity 的 Vulkan 初始化阶段注册呈现回调，三轮均得到 31。未改动正式游戏或系统 Vulkan 属性。

第 4 轮使用新建目录和复制的 Gradle 依赖缓存，从源码离线构建通过。APK SHA-256 为 `92FA641D1A39CFD03725161DFB6CCC5EDD1707C69E42E136AD1EE22629D21B06`。85 份样例记录，观察器 12 个代次，跳过时 6 个代次覆盖全部五种状态。

## 在画面消失时确认读数

[RenderTrial.cs](RenderTrial.cs)在样例内用 EventSystem 做射线检测，确认首个命中为 SampleButton 后派发一次点击事件。它没有模拟触屏手势。协程随后执行遮挡、禁用、销毁和重建。另有一个临时空场景，经历切为活动场景、切回和异步卸载，未测试游戏大地图和复杂资源加载。

两个通道在同一进程内分别读数。第 2、3 轮样例 LateUpdate 分别返回 85 和 84 份记录，含模型数量、位置、命中和组件状态。原有观察器在 Present 回调中返回 12 和 16 个不同代次，跳过阶段分别包含 6 和 7 个代次。三轮观察线程与样例主线程一致，观察器报告错误数为零。重复轮询同一代只算一份。

| 状态 | 第 2 轮 Present 序号 | 第 3 轮 Present 序号 | 观察器内容 |
| --- | --- | --- | --- |
| 可用 | 120 | 150 | Tokens: 7，按钮所属对象 -118 |
| 遮挡 | 150 | 180、210 | Tokens: 8，Covered，底层按钮仍允许交互 |
| 禁用 | 180、210 | 240 | 同一对象，不可交互 |
| 销毁 | 240 | 270 | 按钮和值消失，标题仍可读 |
| 重建 | 270 | 300、330 | Tokens: 8，新对象 -176 |

观察器报告 GameObject ID，样例报告 Button 组件 ID，两者按生命周期比较。顶层命中来自样例自查，观察器只能从文本看到遮挡提示。两个通道按顺序查询，不能当成同一瞬间的原子快照。约 15 FPS 时每 30 次 Present 约隔 2 秒，短暂状态可能漏掉。

## 复测

仓库根目录离线回放，无需设备。

```powershell
python -B -m lab.render_trial.measure lab/render_trial/run2.jsonl
python -B -m lab.render_trial.measure lab/render_trial/run3.jsonl
python -B -m lab.render_trial.measure lab/render_trial/run4.jsonl
python -B -m unittest lab.render_trial.test_measure
```

[构建脚本](../build_arm64.py)沿用原样例工具链，增加 `--render-trial` 才启用实验。指定 `--runtime` 为 VC++ 2013 x64 运行库所在目录。可用 `--modules` 将本机同版本 Gradle 的完整 caches/modules-2 复制到独立临时目录离线构建。首次在线构建遇到部分 Maven 下载失败，实测 APK 从同次生成的 Gradle 工程使用本机缓存离线打包，修正 Present 后重编原生库。

仅在自有测试设备上安装本次构建的样例，确保没有同名既有包。选择明确的设备序列号，在启动样例后立即开始采集。输出路径需尚不存在。

```powershell
$root = Join-Path 'D:\CodexTemp' ('apas-' + [guid]::NewGuid().ToString('N').Substring(0, 9))
python -B lab/build_arm64.py $root --editor $env:UNITY_EDITOR --render-trial --runtime $runtime --modules $modules
& $adb -s $serial install "$root\app\Build\Contract.apk"
& $adb -s $serial shell am start -n io.local.apas.contract/com.unity3d.player.UnityPlayerActivity --es unity -force-gfx-st
python -B -m lab.render_trial.measure "$root\capture.jsonl" --adb $adb --serial $serial
& $adb -s $serial uninstall io.local.apas.contract
```

## 正式客户端尚待验证的条件

1. 用可回滚的测试客户端确认实际绘制入口、每帧 GPU 读回、计算着色器和离屏纹理依赖。读回变化可能直接改变游戏逻辑。样例里已观测到这种像素变化。
2. 在同一可复现流程中，对照正常绘制、跳过、恢复三个阶段的任务文本、区域、血量、场景完成事件和一次无消耗页面往返。检查正式 UI 的命中和遮挡，并验证快照过期时停止操作。
3. 对比相同逻辑帧率下的宿主 GPU 时间、CPU、内存和长时间稳定性。两轮样例帧率有波动，绘制调用减少比例无法换算为实际资源节省比例。
