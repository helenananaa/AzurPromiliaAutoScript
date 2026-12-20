# 实验：ARM64 Vulkan 进程内观察器（自有样例 + 正式客户端只读快照）

最新[启动即跳过渲染的测试](null-results-20261220/README.md)使用独立的 APAS_NULL_TRIAL 实验构建。该构建与 APAS_RENDER_WINDOW 分开使用，保留了默认观察器的只读查询。支持范围、回放和内存对照见报告。

后续[正式客户端资源对照](results-20261220/README.md)使用单独的编译选项进行限时跳过绘制。默认观察器仍然透传绘制。以下是更早的正常绘制记录。

2026-12-20，MuMu 3 号实例（Android 15，x86_64 宿主 + `libnb.so`，游戏 APK 为 ARM64）。实验分两步：先在自有样例 `io.local.apas.contract` 上验证 Vulkan 层和类型化快照，再在 `adb root` 后的 MuMu 上对正式客户端 `com.manjuu.promilia` 做只读快照验证。全程未向正式客户端发送输入，未修改 APK 或游戏数据。测试后已移除临时层文件、清空 `debug.vulkan.layers`、卸载样例、`adb unroot`，并正常重新打开原游戏（PID 19744 在前台）。

## 文件

- [vk_layer_probe.cpp](vk_layer_probe.cpp)：早期最小探针层（加载、枚举、实例/设备/Present 线程名、ELF 粗探）。
- [observer_layer.cpp](observer_layer.cpp)：完整只读观察层 `libVkLayer_apas_observer.so`，层名 `VK_LAYER_APAS_observer`。
  - 透传全部 Vulkan 调用，拦截 `vkCreateInstance`、`vkCreateDevice`、`vkQueuePresentKHR`。
  - 在 `Present` 线程首次出现时记录 TID 和线程名；只有线程名为 `UnityMain` 且 `il2cpp_thread_current()` 非空时才采样（不满足时返回 `present_thread_not_unity_main`，不采样）。
  - 在进程内解析 `/proc/self/maps` 中 `libil2cpp.so` 的 ELF 动态表，按 16 项固定白名单解析 `il2cpp_*` 导出。
  - 每 30 个 Present 在 `UnityMain` 线程通过 `Resources.FindObjectsOfTypeAll` 枚举：
    `UnityEngine.UI.Button`、`UnityEngine.UI.Text`、`TMPro.TextMeshProUGUI`、`UnityEngine.UI.Graphic`。
    输出 `name`、变换层级 `path`、`instance_id`、`active`/`interactable`/`hierarchy` 等；`Text`/`TMP` 另带 `text`；`Graphic` 仅作当前活动 UI 的诊断列表。
  - 快照写入进程内共享缓冲；独立线程监听抽象 socket `apas.observer.<pid>`，只接受 `GET /v1/snapshot`，用 `SO_PEERCRED` 限制 uid 为 0/2000/应用自身，返回固定 schema `apas.observer/v1`，无任何输入或写接口。
- [query.py](query.py)：主机端通过 `adb forward tcp:0 localabstract:apas.observer.<pid>` 查询快照。
- [build_probe.py](build_probe.py)：基于 `lab/build_arm64.py` 构建带探针层的样例 APK（临时工程内给 `SampleWorld.cs` 加了 `LateUpdate` 线程号字段 `tid`，未改 `lab/arm64` 原件）。构建进程需要可加载的微软签名 `msvcp120.dll` / `msvcr120.dll`（编辑器自带目录只有 `msvcr120.dll`）。

## 自有样例结果

- 默认启动：`CreateInstance/CreateDevice` 在 TID 14309 `UnityMain`，`Present` 在 TID 14349 `UnityGfxDeviceW`；观察层拒绝采样。
- 带 `--es unity -force-gfx-st`：`CreateInstance/CreateDevice/Present` 均在 `UnityMain`（PID 17693，TID 17715），C# `LateUpdate` 的 `tid` 同为 17715。
- 层解析样例 `libil2cpp.so`：`nchain=2624`，16/16 白名单导出解析成功。
- 样例快照（查询结果）成功读出：
  - `buttons`: `SampleButton`，路径 `Test panel/SampleButton`，`interactable=true`；
  - `texts`: `Tokens: 7`（路径 `Test panel/SampleButton/Value`）和标题文本；
  - 运行 `measure_arm64.py --tap-sample` 后快照更新为 `Tokens: 8`，按钮与文本的 `instance_id` 改变，`generation` 递增，`error_count=0`。
- 样例原有 `lab/measure_arm64.py --tap-sample` 在观察层启用时仍通过（35/34 份样例快照）。

## 正式客户端结果

`adb root` 后（uid 0，`context=u:r:su:s0`）将 `libVkLayer_apas_observer.so` 临时复制到正式客户端 `lib/arm64/`，设置 `debug.vulkan.layers=VK_LAYER_APAS_observer`，带 `--es unity -force-gfx-st` 重启游戏（PID 19082，TID 19179）。

- 层在正式游戏进程内加载；`CreateInstance`、`CreateDevice`、`Present` 均在 TID 19179、名称 `UnityMain` 的线程。
- 正式包内存中的 `libil2cpp.so` 动态符号表已被修复：`nchain=2699`，16/16 白名单导出解析成功；进程内 170 个程序集里找到 `UnityEngine.CoreModule`、`UnityEngine.UI` 和 `Unity.TextMeshPro`。
- `query.py` 返回 `ready=true`、`main_thread=true`、`generation` 递增、`frame=420`、`error_count=0`。当时游戏停留在版本更新/登录电影页面：
  - `graphics_loaded=226`，活动对象列出的路径包括 `[UI Root]/pageVersionUpdate(Clone)/board/sdkLoggingUi/pre_loadTip/anim/juu1..juu4`、`dot1..dot3`、`viewPlayLoginMovie(Clone)/PlayNode`、`Mask`；
  - `buttons_loaded=10`、`texts_loaded=9`、`tmp_texts_loaded=54`，但该页面没有处于 `activeInHierarchy` 的 `Button`/`Text`/`TextMeshProUGUI`，所以这三个数组当时为空（页面控件是游戏自有 UI 组件/图形）。
- 该结果证明正式客户端上可以：加载只读观察层、在已验证的 `UnityMain` 线程汇合、解析白名单 IL2CPP 导出、经 `FindObjectsOfTypeAll` 读取对象实例、名称、层级路径、实例 ID、激活状态与文本，并通过本地 socket 提供带代次的新鲜快照。

## 登录后主城页面实测

账号登录后（进程 PID 20505，未发送任何输入），观察层继续保持运行并读到主城页面 `[UI Root]/pageMainCity` 的活动 UI：

- `tmp_texts`（`TMPro.TextMeshProUGUI`）活动记录示例：
  - 任务追踪 `module_left_task_hud`：`完成群星的试炼`、`前往弗利斯城邦`、`前往新芽山谷`、`群星的试炼·二`、`风起前夕`；
  - 玩家状态 `modulePlayerHp`：`7501/7501`；编队 `编队`；提示文本 `路上小心…`；
  - 系统信息 `NetworkInfo`：`64ms`；区域提示 `夏露露村`。
- 同页 `texts_loaded=132`（旧 `UnityEngine.UI.Text` 实例均非活动）、`tmp_texts_loaded` 约 600（包含未激活/缓存对象，活动且非空的约 15-23 条）；`buttons_loaded=0`，主城按钮不是 `UnityEngine.UI.Button`，而是游戏自有可点击组件。`graphics_loaded` 曾达到 6108。
- 连续三次查询（间隔约 1.2 秒）：`generation` 31→32→33，`frame` 930→960→990，`sampled_tid=20605`、`thread_name=UnityMain`、`main_thread=true`、`error_count=0`；期间页面飘字数量变化（23→15），说明读到的是实时变化的状态。单次查询往返约 60-95 ms。
- 观察层源码已去掉 `CollectLoadedInstances` 对元素总数超过 8192 直接返回 0 的限制（该限制曾导致主城对象很多时 `graphics` 诊断列表变成 0）；此项修复尚未在设备上重新验证。

## 下一步

- 继续补充几何/命中信息（RectTransform 四角/屏幕坐标、Canvas、EventSystem 顶层 raycast 和遮挡），以及游戏自有可点击组件的最小类型映射，才能满足 `RESEARCH.md` 中静止页面重复查询、遮挡和可交互性的验收。
- 正式客户端测试仍应在受控、可回滚的 root 环境中进行；部署时不要留下临时层文件或系统属性。

## 清理状态

测试后已确认：正式客户端 `lib/arm64` 内无 `libVkLayer*` 文件（文件数恢复 37）；`/data/local/tmp` 无探针文件；`debug.vulkan.layers` 为空；样例已卸载；`adb unroot` 后 shell 恢复 uid 2000；正常重启游戏后 PID 19744 在前台。
