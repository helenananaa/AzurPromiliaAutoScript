# 第一阶段 · 正常渲染时直接查询 Unity 对象

后续进展见[正式包正常渲染观测](vulkan_layer/README.md)和[自有样例跳过绘制对照](render_trial/README.md)。本页仅记录早期基线。

2026-12-20，MuMu 3 号实例，Android 15，x86_64 宿主。两款独立测试应用均使用 Unity 2022.3.62f3、IL2CPP 和 Vulkan。没有使用截图、OCR 或日志判断对象状态。应用只在收到请求时读取自己场景中的对象，不能读取另一个进程的对象。

## ARM64 非开发版实测

在独立包 `io.local.apas.contract` 中，APK 只包含 ARM64 库，图形 API 列表为 [21]。没有 Player Connection 配置，Android 没有 DEBUGGABLE 标志。系统图形统计中 ANGLE 关闭，Vulkan 设备和交换链已创建。测试保留正常渲染，未强制单线程渲染。

[SampleWorld.cs](arm64/SampleWorld.cs) 在 LateUpdate 中按请求查询当前场景、Button 实例、Text、屏幕中心点、EventSystem 最上层命中物和三维对象位置。样例数量是自身的整数字段，和 UI 文本分别读取。[传输代码](arm64/transport.cpp) 只允许本地 shell 或系统 root 身份的连接，返回固定 JSON 后关闭。它不接受任意对象路径、函数名、读写地址或输入命令。采样与测试点击分开，读取端默认不点击。

第二轮 11 秒内取得 35 份快照、35 个不同位置。请求往返中位数 57.19 毫秒，最大 68.59 毫秒，不含前后台检查和轮询等待。下表列出每个阶段第一次被采样的帧，完整字段见[本轮证据](arm64-result.json)。

| 帧 | 按钮实例 | 可交互 | 中心点最上层 | 数量 | 观察 |
| ---: | ---: | --- | --- | ---: | --- |
| 5 | -128 | 是 | SampleButton | 7 | 控件文本为 Tokens: 7 |
| 29 | -128 | 是 | Cover | 8 | 样例按钮点击后出现遮挡，底层属性仍允许交互 |
| 69 | -128 | 否 | SampleButton | 8 | 遮挡消失，但控件已禁用 |
| 99 | 无 | 无 | 无 | 8 | 旧对象已销毁，数量仍保留 |
| 129 | -178 | 是 | SampleButton | 8 | 同名按钮重新创建，实例已变 |

第一轮到达销毁阶段后，主机分类器拒绝了一份未识别的状态。当时未保存该帧，无法确定原因。分类器现在会单独标记新实例尚无命中的情况，且仍要求后续出现可命中的新实例才算通过。第二轮完整通过，未观察到该可选中间状态。这是一次成功复测，不能据此宣布已定位首轮问题。

## x86_64 对照

最初 Unity 许可证尚未就绪，使用 ALAS 自有 HeadlessContract 的既有 Android 构建产物，在临时副本中编译了专用于该样例的 [Update 读取代码](contract_snapshot.inc)。[构建器](build_sample.py) 校验该导出的源文件和链接参数哈希，无法用于其他版本。该开发版实测 45 份快照、45 个不同面板位置，按钮从可交互变为不可交互，场景从 ContractBootstrap 切换为 ContractScene-2。文本在该轮未改变。它只用作对照。

## 复测与边界

构建自有样例时，将 `UNITY_EDITOR` 设为 Unity 2022.3.62f3 的 `Unity.exe` 完整路径，或写入不提交的 `lab/unity-editor.local`（单行 UTF-8）。两个 ARM64 构建入口还支持 `--editor`。构建依赖相邻目录中的 [AzurLaneAutoScript-Headless 样例工程](https://github.com/helenananaa/AzurLaneAutoScript-Headless/tree/570eb74f75bcd3817aa1a3d5063cc952df469bd3/unity/HeadlessContract)。离线回放无需这些工具或工程。

- [ARM64 构建入口](build_arm64.py) 使用本机已有的同版 Unity、NDK、SDK 和 ALAS 样例的包清单。传入尚不存在的 `D:\CodexTemp\apas-<随机十六进制>` 作为独立目录，输出在该目录下的 `app\Build\Contract.apk`。编辑器需有有效许可证和可加载的 Microsoft VC++ 2013 x64 运行库。本次在构建进程中使用微软签名的本机运行库。实际构建分步执行，Unity 编译成功后，因 Android 用户目录设置冲突，改用独立的 `.android` 目录完成 Gradle assembleRelease。构建入口已统一路径，未从空缓存完整重跑此封装。
- 采样脚本不安装应用。确认当前设备运行的是本项目自有样例后，使用 `python -B lab/measure_arm64.py --adb <adb.exe路径> --serial <设备序列号>`。仅验证点击生命周期时追加 `--tap-sample`。它会在包名、前台、PID、图形接口、分辨率、命中和按钮位置都匹配后向样例发送一次点击。使用后移除临时转发。
- 在仓库根目录执行 `python -B -m unittest lab.test_contract` 可离线复核数据一致性、过期判断和上述实测阶段。
- 本次两个测试包已卸载。游戏前台 Activity 和进程号与测试前相同，恢复后 SurfaceFlinger 时间戳继续推进。未核实服务器会话是否续连。

**尚未验证的关键条件**　样例从构建时就拥有场景访问权限，蓝色星原没有这段样例代码。现有结果证明同一台 MuMu 可以运行 ARM64 Vulkan 样例并在正常渲染时返回实时对象。正式游戏仍需独立的运行时观测来源。不能把样例数量、坐标或控件当作游戏数据，也不能把原生 Vulkan 的可用性等同于无渲染已通过。
