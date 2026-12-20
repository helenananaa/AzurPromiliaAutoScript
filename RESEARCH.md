# MuMu 结构化状态研究 · 2026-12-20

## 后续验证

最新[国服 Vulkan 空后端研究](lab/vulkan_layer/null-results-20261220/README.md)在 8 和 4 GiB 实例上分别验证了黑屏启动、进入世界、快照和地图往返。报告区分渲染、限速和模拟器配置的影响。下文所述较早版本只跳过部分绘制。

较晚的[进程内观察记录](lab/vulkan_layer/README.md)已在正常绘制的正式客户端取得运行时 UI 数据。[自有样例](lab/render_trial/README.md)验证同一观察器在保留 Present 时仍能跟踪按钮和文本。之后[正式客户端联合实测](lab/vulkan_layer/results-20261220/README.md)验证了跳过绘制时的主界面状态和大地图往返，并对比了相近帧率下的资源占用。下文保留早期外部接口调查及其当时的判断。

## 正式客户端正常渲染复核

**结论**　当前能确认游戏图层在刷新，但没有从本轮正式客户端对外提供的接口中取得 Unity 对象快照。自有样例的 35 份快照只代表样例。正式包没有接入样例的观察代码。未对游戏执行输入、调试附加、注入、内存读取、重启或图形设置变更。

### 实机交叉检查

[runtime_views.py](runtime_views.py) 对同一前台游戏进程、同一 SurfaceView 图层，在无障碍查询前后分别读取 Android 视图计数和 SurfaceFlinger 呈现时间戳。不保存 XML、图像、原始视图内容或日志。三轮连续采样期间一直是 MuMu 3 号实例、Android 15、国服 1.0.1 / 2645521。另一次独立命令行复核得到相同的视图结构。

| 数据源 | 结果 | 可以得出的结论 |
| --- | --- | --- |
| Activity 与 gfxinfo | UnityPlayer 容器，7 个 Android View。三轮视图帧计数始终为 29 | 此计数没有反映游戏图层的持续呈现 |
| 普通及压缩无障碍树 | 分别为 6、3 个节点。均仅一个末端 Game view，无子节点，无文本及可点击节点 | 当前画面没有通过此路径提供逐控件语义 |
| SurfaceFlinger | 三轮各新增 21、21、20 个呈现时间戳，覆盖各 4.2、4.2、4.0 秒 | 图层仍有新内容提交。不能判断角色可操作、场景完成或某个控件是否存在 |
| 应用 GPU 统计 | Vulkan 设备和交换链均已创建，ANGLE 为 0 | 与先前只声明 Vulkan 的构建设置一致，未出现 ALAS 的 GLES 观察路径 |

游戏的程序集清单中有 UnityEngine.AccessibilityModule。对照本机同版 Unity 2022.3.62f3 的 Android IL2CPP 参考程序集，该模块的公开顶层类型只有 [VisionUtility](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Accessibility.VisionUtility.html)。仅凭这个模块名不能认定已导出游戏 UI。[Android 自定义视图文档](https://developer.android.com/guide/topics/ui/accessibility/views/custom-views)说明应用可以主动提供虚拟子节点。本次未观察到这些节点，不能外推至所有页面。

### 与 ALAS 原始快照对照

复核本机 ALAS 的 G4 历史存档 `evidence/g4-game-init-20260808T172941Z-emulator-5580` 中的 `buttons.after-click.json` 和 `buttons.after-overlay-dismiss.json`。两份快照属于同一进程，采样序号 32 和 39，均含 42 条按钮记录，未截断且错误数为零。按主页面内唯一相对路径匹配到 8 个可比较的主界面入口。它们在公告关闭前后均处于激活、启用、可交互状态，但顶层命中均从 false 变为 true，完整路径的上层容器也变了。这只证明语义目标对应，不能证明对象实例相同。

这说明只取按钮名称、全路径、可交互标志或屏幕坐标都不足以复现 ALAS 的判断。正式客户端若提供可用的对象接口，应至少验证重复查询、对象实例身份、父级变化、顶层命中和采样新鲜度。[Unity 对象枚举接口](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/Resources.FindObjectsOfTypeAll.html)针对调用方所处的 Unity 运行时；它没有提供通过 ADB 指定另一个进程查询对象的功能。[Android GPU Inspector 的帧分析](https://developer.android.com/agi/start)要求可调试的目标应用，当前正式包未标记 DEBUGGABLE。本次未把 GPU 帧数据当作游戏对象来源。

## 对照 ALAS 正式客户端

**修正判断。** 没有 Unity Profiler 只能说明标准开发工具这条路缺少入口。ALAS 的正式客户端同样没有下表中的 Player Connection 配置，但它能在专用 Android 环境中生成对象快照。该能力来自运行环境内的观察器，不能由 APK 类型、Unity 版本或类名直接推断。

本次只读核对了两个已安装的 APK、Android 应用图形统计和本地 ALAS 对照包，未重启或操作两款游戏。碧蓝航线 9.8.3 的包哈希、签名和船坞往返结果来自本地实验记录，本仓库未附这些记录。

| 同一轮对照 | 碧蓝航线 9.8.3 | 蓝色星原 1.0.1 | ALAS HeadlessContract |
| --- | --- | --- | --- |
| Unity | 2022.3.62f3 | 2022.3.62f3 | 2022.3.62f3 |
| Player Connection 配置键数 | 0 | 0 | 5 |
| 构建图形接口，按包内顺序 | GLES3、Vulkan | Vulkan | Vulkan、GLES3 |
| 环境 | Redroid 原生 x86_64 | MuMu x86_64 上的 ARM64 应用，Native Bridge | 仅检查本地文件 |
| 应用图形统计 | ANGLE 1，GLES 上下文 1，Vulkan 设备和交换链均 0 | ANGLE 0，GLES 上下文 1，Vulkan 设备和交换链均 1，Vulkan 引擎为 Unity | 未运行 |

构建接口编号对照 [Unity 2022.3 GraphicsDeviceType](https://github.com/Unity-Technologies/UnityCsReference/blob/2022.3/Runtime/Export/Graphics/GraphicsEnums.cs#L1282-L1307)。[Android 的 ANGLE 说明](https://developer.android.com/games/develop/vulkan/overview#angle)区分 GLES 应用和直接使用 Vulkan 的应用。GLES 上下文可以与 Vulkan 并存，统计值本身无法指认每一帧的来源。蓝色星原在本次构建中只声明 Vulkan，没有足够依据认为它会经过 ALAS 使用的 GLES 帧交换路径。

### ALAS 的实测和复用边界

- [G3 测试记录](https://github.com/helenananaa/AzurLaneAutoScript-Headless/blob/570eb74f75bcd3817aa1a3d5063cc952df469bd3/docs/g3-validation-report.md)区分渲染工作线程和 Unity 主线程。只有经验证的主线程采样才能作为对象快照。[G4 正式包验证](https://github.com/helenananaa/AzurLaneAutoScript-Headless/blob/570eb74f75bcd3817aa1a3d5063cc952df469bd3/docs/g4-preflight-report.md)在国服 9.7.10 上记录到最多 59 个 Button，其中最多 9 个激活，并验证公告遮挡和设置页往返。
- ALAS 仓库版本 `570eb74` 的原生观察器只在确认的主线程采集限定类型。独立的 [Python 状态读取逻辑](https://github.com/helenananaa/AzurLaneAutoScript-Headless/blob/570eb74f75bcd3817aa1a3d5063cc952df469bd3/python/alas_headless/oracle/core.py)复核进程、时效、采样序号和字段完整性。每个字段族可以单独判为不可用。UI 以外的部分船厂、活动和世界地图数据使用碧蓝航线特有的 Lua 读取逻辑。
- 两款正式包的程序集清单都有 UnityEngine.UI、Unity.TextMeshPro、Unity.InputSystem 和 Assembly-CSharp。这支持优先比较控件语义，但不能证明运行时字段可读。ALAS 的 [ARM64 记录](https://github.com/helenananaa/AzurLaneAutoScript-Headless/blob/570eb74f75bcd3817aa1a3d5063cc952df469bd3/docs/arm64-redroid-end-to-end-runbook.zh-CN.md)验证过原生 ARM64 环境，不能替代 MuMu 转译环境验证。
- 目前蓝色星原没有通过运行时对象验收。状态采样和无渲染应分开验证。自有测试场景应保留正常渲染，先验证静止时连续查询、弹窗遮挡、页面销毁和采样序号推进。真实游戏仍需要可用的进程内观测来源，背包数量等业务数据也需要独立验证。

## 直接读取实验

本轮不使用日志、截图或 OCR。对照同为 Unity 2022.3.62f3 的国服 APK 与 ALAS HeadlessContract 开发包。游戏运行在 MuMu 3 号实例，检查前后前台 Activity 和 PID 一致。ALAS 对照包只在电脑上解析，未安装到 MuMu。

**运行时。** 当前游戏包没有 Android DEBUGGABLE 标志。设备多次检查均未看到该包的 Unity ADB Profiler 入口。游戏的 boot.config 未列出所检查的 5 个 player-connection 配置项，ALAS 开发包 5 项均有。只比较键名。两份包的 AndroidProfiler 字段均为 false，单靠此字段不能区分两者。

[Unity 2022.3 Profiler 文档](https://docs.unity3d.com/2022.3/Documentation/Manual/profiler-profiling-applications.html)要求目标应用使用 Development Build。[脚本调试文档](https://docs.unity3d.com/2022.3/Documentation/Manual/ManagedCodeDebugging.html)还要求构建时启用 Script Debugging。本次未发现可用的官方运行时入口，未获取实时实例、背包、田地、玩家坐标或镜头数据。即使能连接性能分析器，仍需验证是否能获得所需字段。

**安装包。** 通过 UnityPy 直接读取 globalgamemanagers、level0 和分片的 globalgamemanagers.assets。检查游戏内置场景 `Assets/Scene/Main.unity` 的所有父子引用和对象归属。每个 Transform 必须在同一场景中归属于唯一 GameObject，所有节点必须从根可达。MonoBehaviour 仅解析公共头部与脚本引用，不解读自定义字段。另行检查的 9 个 UnityFS 资源包由解析器报告加密，未继续处理。

| 项目 | 游戏内置启动场景 |
| --- | --- |
| 层级 | 9 个根，161 个 GameObject，154 个 RectTransform 和 7 个普通 Transform |
| 组件 | 186 个 MonoBehaviour 引用全部解析，其中 Image 63、Text 48、Button 6、Toggle 20、InputField 6、EventSystem 1 |
| 相机默认值 | 主相机透视，视场角 60°。UI 相机正交。均为序列化初值 |
| 脚本记录 | 21,225 条 MonoScript 记录。选查的 10 个类名均在 Assembly-CSharp 记录中出现，启动场景对它们的组件引用均为 0 |

`PageBigMap` 有 10 条同名记录，`HomeStore` 有 5 条，`PageBag`、`HomeStoreModule_Crop`、`HomeBuildData`、`HomePetData`、`HomeSeedsCsv`、`PageHomeCropPet`、`PageHomeCropBox` 和 `PlayerDataCenter` 各 1 条。此处按简单类名计数，不能据此给出运行实例数或字段值。

**为什么启动场景不足以还原当前 UI。** 对照包的 level0 只有一个 GameObject，未序列化 Button 或 Text。[HeadlessContractProbe.cs](https://github.com/helenananaa/AzurLaneAutoScript-Headless/blob/570eb74f75bcd3817aa1a3d5063cc952df469bd3/unity/HeadlessContract/Assets/Scripts/HeadlessContractProbe.cs) 在 AfterSceneLoad 后创建 Canvas、StatusText 和 ContractButton。即使能完整读取该场景文件，也会漏掉这些运行后才创建的对象。

后续若取得支持观测的游戏测试构建或开发方提供的只读数据接口，优先在地图静止时连续查询控件实例，核对关闭后实例失活或销毁，再用无消耗的背包页面核对一项可见数量。只有读到随实际操作变化的对象字段才计为运行时读取通过。

## 目前能读到什么

游戏的 Unity 日志主动报告部分内部事件。可以确认某帧发生了页面切换、某个场景加载到了哪一步。静止画面上无法随时重新查询完整控件树。ALAS 依靠进程内观察器提供类型化快照，能单独检查控件、坐标和遮挡。这里复用了它的状态校验思路，没有接入该观察器。

| 途径 | 证据与限制 |
| --- | --- |
| Android UI Automator 和 Activity 视图 | 多页只见 Game view、UnityPlayer 等容器。没有得到游戏内部按钮、文字或边界。客户端未标记 DEBUGGABLE，未发现针对该包的 Android 测试 instrumentation |
| Unity 日志 | 解析 SceneVisibility、GameFlowTask 和 RealTimePetCatch 的特定格式。UIApply 只代表引擎的场景可见性记录。退出瞄准的请求不作为退出成功 |
| 应用保留的 MJLog | 可回放页面开关、同时报告的标签数量和部分场景流程。与 logcat 可能来自同一日志调用，不能视为两套独立真值 |
| 高频状态 | 仅在一份历史文件的 8 条加载异常里看到相机位移三元组。未取得连续角色坐标、相机朝向、实体列表、背包数量、种子队列或任务奖励结果 |

## 实机对照

对照用画面仅在内存中查看，解析工具不使用图像。更新时界面已有退出和确定按钮，UI Automator 却返回 0 个可点击节点。进入游戏后日志报告的场景为 `unity_charluluvillage_art`。本次共解析 15 条事件，logcat 和 MJLog 的类型、名称、帧号、数量和顺序全部一致。

| 操作 | 打开帧 | UIApply 隐藏帧 | 关闭帧 | UIApply 恢复帧 |
| --- | ---: | ---: | ---: | ---: |
| 第一次开关大地图 | 8801 | 8822 | 8919 | 8919 |
| 第二次开关大地图 | 10146 | 10162 | 10280 | 10280 |

两轮均核对了地图和返回后的世界画面。第二轮启动实时监听，依次收到 open、world_hidden、close、world_visible。日志时间到采样结束时的设备时钟差分别为 576、487、187、166 毫秒。这些数值包含轮询等待，不能用于估计点击延迟。地图停留期间观察到过期提示。事件本身不能确认界面已可操作。

## 回放结果

截至此次实测结束，设备保留 12 月 18 日至 20 日共 10 份 MJLog，含更新前后的数据。每份独立回放，累计 389 条打开和 386 条关闭事件，48 种页面或模块标签，最多同时 3 个。回放时未发现标签数冲突，2 份文件结束时仍有标签。没有逐帧真值，无法据此估算漏报率。举例，背包、耕作小屋和种子管理各有 14 条切换记录，这些记录不含库存或队列内容。

对每份文件内的开始、单次 SceneReady、同类完成进行配对，使用同一设备的记录时间。下表仅计算 SceneReady 到完成之间的间隔。

| 流程 | 配对数 | 最短 | 中位数 | 最长 |
| --- | ---: | ---: | ---: | ---: |
| 场景切换 | 47 | 1.883 秒 | 5.325 秒 | 30.600 秒 |
| 场景内传送 | 23 | 1.320 秒 | 3.674 秒 | 5.451 秒 |

另有 3 条 SceneReady 未见对应开始，1 次场景切换和 1 次传送缺少完成记录。传送数据全部来自历史记录。本次登录的场景就绪与切换完成相差 14.048 秒。没有实测角色最早可操作的时刻。

## 实时监听的边界

监听前记录设备时间和前台进程，只解析此后该 PID 的 Unity 信息。每轮核对前台、进程和时间窗。发现时钟跳变、采样中断、前台丢失或进程改变就结束。未知格式、帧号回退或数量冲突会清空标签推断。2 秒有效期是本次研究采用的保守值，未按任务调优。该机制无法排除轮询间发生又恢复的切换，也不能恢复丢失的日志。

下一项关键验收是在静止页面、嵌套弹窗和场景加载过程中，从独立的实时来源重复读取同一控件的可见性、可交互性及文本，并能检测过期和遮挡。在此之前，页面事件适合做流程对照，不能单独驱动无人值守操作。
