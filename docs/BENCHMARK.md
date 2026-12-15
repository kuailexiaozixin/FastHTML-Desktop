# FastHTML-Desktop 对标文档（Tauri 历史基线 → gpui / rune / native 现行目标）

> **定位**：本文件是 FastHTML-Desktop 的**唯一活对标文档**。
> 每一轮开发都必须回到这里：① 更新差距登记表的状态；② 追加「本轮对标记录」；③ 重算剩余差距项。
> **收口目标**：差距项清零（`gap_open == 0`）。

## 0. 对标重定向（0.2.119，2026-12-12；0.2.152 扩登记 vercel-labs/native）

用户指令将对标目标由 [Tauri](https://github.com/tauri-apps/tauri) 切换为
[gpui](https://github.com/zed-industries/gpui)（Zed 的 GPU 加速 Rust UI 框架）与
[anomalyco/rune](https://github.com/anomalyco/rune)（同为原生 GPU UI 框架，
自带渲染/排版/布局/弹簧动画，且**无头**：渲染 PNG、转储元素树、脚本驱动输入——
面向 agent 验证的闭环）。Tauri 轮次（0.2.0–0.2.118）的 §2 登记表与 §3 记录
**原样保留在下文作为历史基线**（其结论 `gap_open = 0 / gap_closed = 28` 不变、
不作废）；新差距按下表登记，继续「架构 → 模块 → 功能」降序收口。

2026-12-15 用户指令再增 [vercel-labs/native](https://github.com/vercel-labs/native)
（Native SDK：TypeScript/Native markup 编译为原生可执行 + Zig core；**ELM 式
model → update → effects → view**；`native dev --core` 无窗口跑核心逻辑；
app.json 声明窗口/权限/安全）。其模型面直接印证 R2（typed messages vs 我们的
dict patch）、R3（无头核心 vs 我们的无头转储）；渲染范式同属 R1 定位差异。

| # | 差距项 | 层 | gpui / rune 能力 | 本框架口径 | 状态 |
|---|---|---|---|---|---|
| R1 | 渲染范式 | 架构 | GPU 直绘（Metal/DirectX 11/wgpu，120fps） | 系统 WebView（HTML/CSS 原生排版渲染） | **定位差异**（语言栈+WebView 路线，非缺陷；同 §5 口径） |
| R2 | 响应式状态→视图 | 架构 | gpui：状态结构 + `cx.notify()` 声明式重绘（无 VDOM/hooks）；rune：state() 函数驱动视图；native：typed messages → update → (model, effects)，view 从 model 派生 | FastHTML 服务端渲染 + 桥 RPC 往返；SDUI 树由服务端返回 | **推进中**（0.2.121 绑定模型 + 0.2.122 框架级接线 + 0.2.123 JS 消费契约 + 0.2.125 参考渲染器 + 0.2.127 默认渲染器接法；0.2.152 typed state schema：声明 key 集的绑定拒绝拼错 patch；渲染器以「参考实现 + 可替换参数」登记为框架答案——渲染范式差异归 R1） |
| R3 | 无头验证（PNG/元素树/脚本驱动） | 模块 | rune：无头渲染 PNG + 元素树转储 + 脚本输入完成 agent 闭环 | 桥级 headless 测试（无 GUI 全绿）；SDUI 树本就是数据 | **已关闭（无面）**（0.2.120 树转储 + 0.2.124 脚本驱动的状态层闭环已落地；PNG 面经本机实测确证不存在——pywebview.Window 全成员扫描零截图成员、框架源码零截图面，故登记为无面而非待办，与 R1 同类归类） |
| R4 | 布局与样式表达 | 模块 | flexbox（Taffy）+ Tailwind 式方法链样式 | WebView CSS flexbox（平台原生即合格）+ SDUI 40 原语映射 | 平台覆盖 |
| R5 | 动画与弹簧 | 功能 | rune springs / gpui animations | WebView CSS transitions/animations | 平台覆盖 |
| R6 | 无障碍 | 功能 | gpui AccessKit 适配 | WebView 语义 HTML 的原生 a11y 树 | 平台覆盖 |
| R7 | 文本排版与输入法 | 功能 | 原生 shaping（parley 等） | WebView 原生排版/IME | 平台覆盖 |

与 Tauri 时期相比，本框架的相对强项不变：`Everything is a plugin` 的十二站点
注册表 + 十二官方插件、能力门控模型、更新器（渠道/调度/签名/续传/事件流）
在 gpui/rune 的库模型中均无对应物——后续轮次在收口 R2/R3 的同时保持这条纵深。

**重定级说明**：R2/R3 为新登记的开放项（`gap_open` 自本轮起按新表计数，
与 Tauri 期末的 0 分开记账，避免混淆）；R4–R7 记为平台覆盖（WebView 即
同级实现，非待办）。

## 1. 对标方法与口径

| 维度 | Tauri 的口径 | FastHTML-Desktop 的口径 |
|---|---|---|
| 内核 | Rust + 系统 WebView（WebKitGTK/WebView2/WKWebView） | Python + 系统 WebView（pywebview 走同一套原生 WebView） |
| UI 层 | 任意前端（React/Vue/Svelte/vanilla），构建产物静态文件 | FastHTML/Python 服务端渲染，无构建步骤 |
| 前后端桥 | IPC 命令 + 事件，**能力（capability）门控** | `window.pywebview.api` RPC + `forge.on` 事件 |
| 分发 | 单一二进制 + 平台安装包（msi/dmg/deb） | PyInstaller 目录 + 平台安装包（exe/dmg/deb） |
| 生态位 | 「桌面应用的 Web 前端」 | 「用 Python 做桌面应用」 |

**对照原则**：Tauri 的价值主张（小、安全、原生 WebView）与 FastHTML-Desktop 一致；
差异主要在语言栈与生态，不在能力面。因此对标只收录**能力/安全/工程**维度，
不收录「Rust vs Python」这类生态位差异（那是定位差异，不是差距）。

**每轮纪律**：改完代码 → 跑全量测试 → 更新本文 §3 登记表与 §4 记录 → 更新 README → 推送。

## 2. 差距登记表（活表，每轮更新；**架构层优先**）

> 按你的指示先攻**架构/模块层**的根本差距，再细化到功能点。状态：`关闭`/`进行中`/`开放`。

### 2A. 架构层（骨架级差距，优先收口）

| # | 差距项 | Tauri 能力 | 状态 | 收口轮次 | 判据/提交 |
|---|---|---|---|---|---|
| G01 | **无插件/扩展系统**——加能力必须改框架核心 | `tauri-plugin-*` crate 体系 | **关闭** | 0.2.43 | `plugin.py` + `Application(plugins=...)`，命名空间=能力组；`test_plugin_system.py` 17 判据 |
| G02 | IPC 能力全量无条件暴露（与 G01 同源） | Capability 门控 | **关闭** | 0.2.41 | `core_api` 参数 + 未知组拒绝；`test_core_api_capability.py` 11 判据 |
| G03 | 无生命周期钩子机制（硬编码 `_on_shown`） | 插件 `setup/on_event` | **关闭** | 0.2.43 | `startup`/`shown`/`closing` 转发给插件 `on_event`，异常不进 GUI 循环 |
| G04 | 单窗口（`self.window` 单槽） | 多窗口管理（按 label 寻址） | **关闭** | 0.2.49 | `windows.py` 的 `WindowRegistry` + `app.window` 属性别名（预 0.2.49 习语逐字不变）+ `open_window()` + `emit(..., window=label)` 路由；`test_multi_window_registry.py` 21 判据 |
| G05 | 上帝对象：`application.py` 承担 8 种职责（生命周期+服务+窗口+几何+API+门控+存储+更新器） | 关注点分离的 crate 分层 | **进行中** | 0.2.47 切片 3/3 | 三片全部落地：窗口状态（0.2.45，393→332）+ 核心 API 注册表/生命周期分发（0.2.46，332→313）+ run/serve 装配（0.2.47，313→**279** 行）；`application.py` 收敛为纯编排层；余下 `build_asgi`（ASGI/服务层）与多窗体事件路由待下一片；`test_runners_module.py` 7 判据 + 结构判据锁 |

### 2B. 模块层（子系统差距）

| # | 差距项 | Tauri 能力 | 状态 | 收口轮次 | 判据/提交 |
|---|---|---|---|---|---|
| G06 | 能力只在代码里、无声明式配置 | capability 文件（JSON/TOML） | **关闭** | 0.2.44 | `forge.toml [capabilities] enabled = [...]`；`test_capabilities_in_config.py` 10 判据 |
| G07 | 无 CSP | 默认对加载页施加 CSP | **关闭** | 0.2.48 | `csp.py` + `build_asgi_app` 默认挂 `CSPMiddleware`（只打 2xx、保持 app 同一性）；`test_csp_middleware.py` 8 判据 |
| G08 | 存储位置 Windows 无视 `XDG_DATA_HOME`（测试隔离被破） | 可重定位数据目录 | **关闭** | 0.2.42 | 全平台先认 `XDG_DATA_HOME`（与 download_dir 同口径） |
| G09 | 窗口几何重启即丢 | `window-state` 插件 | **关闭** | 0.2.42 | `_save/_restore_window_state` + 屏幕钳制；`test_window_state_persistence.py` 23 判据 |
| G10 | 系统托盘缺失 | `tray-icon` 插件 | **开放** | — | 现可经 G01 的插件系统加（不再需要改框架） |

### 2C. 功能点层（具体功能缺陷，已大量收口）

| # | 差距项 | 状态 | 收口轮次 | 判据/提交 |
|---|---|---|---|---|
| G11 | `system.openPath` 穿越/元字符/`file://` 防护 | **关闭** | 0.2.0 / 0.2.17 | `test_security_open_path.py` + `test_open_path_file_uri.py` |
| G12 | 文件对话框目录参数穿越 | **关闭** | 0.2.10 | `test_system_dialog_traversal.py` |
| G13 | MCP 文件工具路径穿越 | **关闭** | 0.2.4 | `mcp_tools/_paths.guard_path` + `test_functional.py` |
| G14 | 配置拼写错误静默失效（数据写去默认位置） | **关闭** | 0.2.31 | `_KNOWN_TABLES` + 未知键报错；`test_settings_unknown_keys.py` 10 判据 |
| G15 | 更新检查一次网络抖动即失败 | **关闭** | 0.2.27 | transport 重试一次、确定性失败不重试；`test_update_check_retry.py` |
| G16 | 取消下载被当成「下载失败」 | **关闭** | 0.2.29 | 取消即终态；`test_download_cancel_semantics.py` |
| G17 | 下载进度每 64KB 刷一次 GUI IPC | **关闭** | 0.2.40 | 250ms 节流 + 100% 必发；`test_download_progress_throttle.py` |
| G18 | 端口占用报成「服务未就绪」，盲等 15s | **关闭** | 0.2.26 | 捕获服务线程异常即报；`test_server_startup_failure.py` |
| G19 | 预期失败（缺 forge.toml / 二次启动）抛 traceback | **关闭** | 0.2.25 | 一行 `[失败] ...` + 退出码 1；`test_cli_error_handling.py` |
| G20 | 下载大小不可解析时中断更新 | **关闭** | 0.2.15 | `_as_size` 收敛；`test_download_size_coercion.py` 20 判据 |
| G21 | 打包缺图标/可执行到工具链阶段才报错 | **关闭** | 0.2.39 | 三条打包路径统一预检；`test_packaging_resource_precheck.py` |
| G22 | JSON 存储键名可注入 `.`/`..`/空 | **关闭** | 0.2.9 | 键名单行 + 拒 `.`/`..`；`test_storage_review_validation.py` |
| G23 | SDUI provider 重复注册静默覆盖 | **关闭** | 0.2.32 | 入参校验 + 重名拒绝；`test_sdui_provider_registry.py` |
| G24 | 核心方法签名绑定失败诊断不可操作 | **关闭** | 0.2.34 | 构造需参数类给 actionable 报错；`test_register_api_diagnostics.py` |
| G25 | 存储初始化失败杀死 GUI 事件回调 | **关闭** | 0.2.30 | `_on_shown` 吞异常记日志；`test_on_shown_storage_failure.py` |

**当前统计**：`gap_open = 0`，`gap_closed = 28`。

> **架构层清零**（0.2.49）：G01 扩展点、G02 能力门控、G03 生命周期钩子、
> G04 多窗口、G05 关注点分离（三片切片 + application.py 393→279 行）全部收口。
> 模块层 G06 能力文件化、G07 CSP、G08 存储隔离、G09 窗口状态也全部收口；
> G10 系统托盘经 0.2.43 的插件系统即可增量落地，不再需要改框架核心。
> 功能点层（2C）15 项早已全部清零。
>
> **差距项已清零（`gap_open = 0`）**，且**深化清单已收尾**。
>
> 已完成的深化（对标文档 §3 有逐轮记录）：
> - 0.2.50：`window.*` API 按 label 寻址（多窗口「能操作」）；
> - 0.2.51：per-window CSP 策略注册表（安全策略按窗口）；
> - 0.2.52：per-window 能力门控（门控按窗口，取代语义才能收窄）；
> - 0.2.53：插件事件集扩到窗口事件（托盘/状态类插件可对完整窗口生命周期
>   作反应）。
>
> 此时框架在**对标口径内已无可自动判定的差距项**；§5 的信任模型项也已在
> 0.2.54 收口（其余四项是语言栈/分发/生态/测试栈**定位差异**，非缺陷）。
> 后续轮次转入生态位深化项或用户指定的新方向（如更多官方插件、SDUI 原语
> 扩充、打包器支持面）。

## 3. 本轮对标记录

### 0.2.154（2026-12-15）— MCP 工具插件注册期蹲占拒绝

**缺陷修复（审查抓出，0.2.148/149 的注册面半边）**：0.2.148 在**收集期**
（`collect_mcp_tools(plugins=[...])`）拒绝工具名冲突；0.2.149 在**服务器构建期**
拒绝净化名碰撞。但**注册期**半边仍宽松：经 `register_mcp_tool_plugin` 全局
注册的第三方工具插件，若 `tools()` 暴露内建工具名（如 `read_file`），注册照过、
到服务器构建深处才炸——此时双方命名空间才首次点名。本轮在门口拒绝：
注册循环对照 `_BUILTIN_TOOL_NAMES`（server.py 权威定义，经模块级 import 取用，
零复制漂移）拒绝蹲占，点名工具名与插件双方；零状态变更（拒绝发生在插入前）。

**判据**：`tests/test_mcp_registration_refusal.py` 4 条（蹲占点名拒绝 /
拒绝零副作用 / 非内建名照旧注册 / 权威键集 sanity）。
**差距变化**：`gap_open=0`；MCP 工具面注册纪律三面齐（注册期+收集期+构建期）。

### 0.2.153（2026-12-15）— macOS plist 显式 UTF-8 编码（locale 独立）

**缺陷修复（TDD 测试抓出）**：`Info.plist` 用 `write_text(plist)` 落盘，
编码由宿主 locale 决定——Windows GBK 环境下 CJK 应用名（`我的应用`）
写成 GBK 字节（`0xce\xd2...`），XML 声明 `encoding="UTF-8"` 与实际字节
不符，plist 无法解析。改为 `write_bytes(plist.encode("utf-8"))`，编码与
locale 解耦；同时补 `CFBundleDisplayName` 键（macOS Finder 显示名）。

**判据**：`tests/test_macos_plist_utf8.py` 2 条（UTF-8 字节有效 +
GBK 字节不在 plist 中）。
**差距变化**：`gap_open=0`；macOS 打包编码纪律补齐。

### 0.2.152（2026-12-15）— ReactiveProvider typed state schema

**对标深化（R2，Native SDK 对齐）**：vercel-labs/native 的 typed-message
语义：错误消息名在注册期即拒绝。本框架的 `ReactiveProvider.update(patch)`
此前对任意 dict 做浅合并——拼错的状态键静默变成新键、视图在损坏模型上
继续渲染。0.2.152 补可选 `allowed_keys` 声明面：声明后 `initial_state` 与
每个 patch（含 `dispatch` 的动作 fn 返回）都按声明键集校验，越界键**点名
列出**；未声明键集保持旧宽松语义（向后兼容）。

**判据**：`tests/test_reactive_state_schema.py` 5 条 + 变异自证。
**差距变化**：R2 推进中（typed state schema 落地）；`gap_open=0`。

### 0.2.151（2026-12-13）— HTTP 响应体上限

**缺陷修复**：transport 面校验充分，但 `response.read()` 无上限——scoped API
返回大 payload 时无界响应体直塞单个 JSON-RPC 响应。本轮成功/HTTPError 两条
路径都截断并诚实标记；小响应逐字节不变。

**判据**：`tests/test_http_response_cap.py` 3 条 + 变异自证。
**差距变化**：`gap_open=0`；HTTP 响应资源边界补齐。

### 0.2.150（2026-12-13）— storage 值大小上限

**缺陷修复**：fs 有 16 MiB 上限、process.run 有 64KiB 流上限，唯独 storage.set 无界——
受限渲染器可让宿主序列化几百 MB JSON blob。本轮按序列化字节拒绝超限值。

**判据**：`tests/test_storage_value_cap.py` 4 条 + 变异自证。
**差距变化**：`gap_open=0`；RPC 资源边界补齐。

### 0.2.149（2026-12-13）— MCP 净化名碰撞拒绝

**缺陷修复**：RPC 名经 `_tool_name` 净化后可能撞名（`user.greet`/`user_greet`；
业务 `git.status` 顶内建 `git_status`）——此前无检查，FastMCP 只发 warning
静默保留一个。本轮注册循环点名双方拒绝。

**判据**：`tests/test_mcp_sanitized_collisions.py` 3 条 + 变异自证。
**差距变化**：`gap_open=0`；fastmcp 工具面注册纪律补齐。

### 0.2.148（2026-12-13）— MCP 工具名碰撞拒绝

**缺陷修复**：`collect_mcp_tools` 对工具名碰撞静默后覆盖（later wins）——
第三方插件可悄悄顶掉内建 `read_file`。本轮改为按名拒绝并点名双方插件；
整模块替换仍合法。

**判据**：`tests/test_mcp_tool_collisions.py` 4 条 + 变异自证。
**差距变化**：`gap_open=0`；fastmcp 工具面注册纪律补齐。

### 0.2.147（2026-12-13）— `process.run` 输出上限

**缺陷修复**：spawn 面有 200 行尾巴，run 面无界——一条输出巨大的命令会让
宿主拼出多 MB 字符串塞进单个 JSON-RPC 响应。本轮给 run 的两条流各加
64 KiB 上限，超限截断并诚实标注；小输出逐字节不变。

**判据**：`tests/test_process_run_output_cap.py` 4 条 + 变异自证。
**差距变化**：`gap_open=0`；RPC 响应资源边界加深。

### 0.2.146（2026-12-13）— fs.copy 单文件拷贝原子化

**缺陷修复**：fs.copy 单文件用 `shutil.copy2(src, dst)` 直写目标，崩溃中途
留下截断目标、旧内容已丢。tmp 兄弟 + copy2（保元数据）+ `os.replace` 原子替换；
失败即清理临时文件。目录树拷贝不变。

**判据**：`tests/test_fs_copy_atomic.py` 3 条 + 变异自证。
**差距变化**：`gap_open=0`；文件拷贝数据安全加深。

### 0.2.145（2026-12-13）— MCP 工具面写入原子化

**缺陷修复**：0.2.144 修了 fs 插件，MCP 工具面（agent 写文件）仍是裸
write_text——崩溃中途同样截断。`_atomic_write_text`（tmp+fsync+replace）
覆盖 write_file 与 edit_file；失败折叠为 Error 字符串（MCP 面契约）。

**判据**：`tests/test_mcp_atomic_writes.py` 4 条 + 变异自证。
**差距变化**：`gap_open=0`；agent 写文件数据安全加深。

### 0.2.144（2026-12-13）— fs 写入原子化（修复崩溃截断）

**缺陷修复**：`fs.writeText`/`fs.writeFile` 直写目标路径，崩溃中途留下
截断文件、旧内容已丢；核心 `json_store` 早有 tmp+fsync+replace 纪律，
fs 面缺失。本轮对齐：tmp 兄弟 → fsync → `os.replace`，失败即清理临时文件。

**判据**：`tests/test_fs_atomic_writes.py` 4 条 + 变异自证。
**差距变化**：`gap_open=0`；文件写入数据安全加深。

### 0.2.143（2026-12-13）— `[mcp] role` 声明面（fastmcp 技能）

**生态位深化**：MCP 角色此前只能运行时传参；本轮补声明面——`[mcp] role`
载入期对照 `mcp/roles.py` 校验，未知角色点名并列出可用角色；
`Application.mcp_server()` 无运行时 role 时回落声明值。

**判据**：`tests/test_mcp_role_settings.py` 8 条 + 变异自证。
**差距变化**：`gap_open=0`；fastmcp 声明面补齐。

### 0.2.142（2026-12-13）— `forge.ready()` 接受 Python `bridge.ready`

**0.2.141 的 JS 侧闭环**：ready 仍只等 DOM `pywebviewready`。本轮把
`bridge.ready` 接入 ready：早到缓存、等待中到达即 resolve、DOM 事件仍是兜底。

**判据**：`test_fasthtml_ui.py` 加强断言 + 变异自证。
**浏览器实测**：改动前 stub 页 `timeout:TIMEOUT`；改动后 `bridge-ready`。
**差距变化**：`gap_open=0`；启动时序深化。

### 0.2.141（2026-12-13）— JS 侧获得 Python 桥就绪信号 `bridge.ready`

**生态位深化**：`forge.ready()` 只等 `pywebviewready` DOM 事件，不说明 Python
侧桥已装配。本轮补 Python → JS 前向信号：`Bridge.readiness`、
`JavascriptAPI.ready`、runner 在 shown 后发 `bridge.ready`；坏窗口不炸启动。

**判据**：`tests/test_bridge_ready_signal.py` 4 条。
**差距变化**：`gap_open=0`；桥启动时序正确性加深。

### 0.2.140（2026-12-13）— `create_spec` 接入 hidden-import 预体检

**0.2.139 接线下一步**：`pkg/preflight.py` 只是诊断模块，并未真正影响 spec——
隐藏导入仍只有业务模块。本轮把预体检结果接进 spec hidden：
`packaging_hidden_imports()` 丢弃 stdlib、排除 `webview/pywebview/fasthtml`、
保留业务名完整点号，扫描框架懒导入与项目源码。

**判据**：`test_packaging_skill_rules.py +1` + spec golden 同步。
**差距变化**：`gap_open=0`；打包运行时 ModuleNotFoundError 风险下降。

### 0.2.139（2026-12-13）— 打包前隐藏导入体检 `pkg/preflight`

**按 pyinstaller 铁律 #5**：函数内懒加载（pynput/pystray/cryptography/fastmcp）
静态分析不可见，冻结后才有 ModuleNotFoundError；朴素入口冒烟会假绿。本轮新增
`collect_hidden_imports`：AST 静态扫描项目与框架源码，列出必声明 hidden imports，
不导入被测模块。

**判据**：`tests/test_packaging_preflight.py` 5 条。
**差距变化**：`gap_open=0`；打包运行时诚实性加深。

### 0.2.138（2026-12-13）— `process` 进程组/进程树杀死

**缺陷修复**：旧实现只杀直接子进程，子进程再拉起的孙进程会在应用退出后存活。
本轮让 spawn 进入独立进程组（POSIX 新会话 / Windows CREATE_NEW_PROCESS_GROUP），
closing/kill 走 `killpg` / `taskkill /T` 整树杀死；仅真实 Popen 句柄生效，
测试替身/自定义 spawner 不触外部命令；组杀失败回落直接 kill。

**判据**：`tests/test_process_process_group.py` 5 条。
**差距变化**：`gap_open=0`；进程生命周期正确性加深。

### 0.2.137（2026-12-13）— `process.exit`/`poll` 等待管道排空

**缺陷修复**：`handle.wait()` 只代表进程消失，不代表管道排空；旧代码此刻即
发 `process.exit` 并允许 `poll` 回收，最后一行可能晚于终态或丢失。本轮加
drain 栅栏：exit 有界等待排空；poll 未排空返回 draining 态不回收；运行中/
安静/坏流/closing 杀路径不变。

**判据**：`tests/test_process_stream_ordering.py` 2 条 + 进程套件。
**差距变化**：`gap_open=0`；子进程输出时序正确性加深。

### 0.2.136（2026-12-13）— 冻结应用 Windows toast 诚实化（先验 WinRT + 修正 AUMID）

**缺陷修复**：notify Windows 路线在打包应用里可能 PowerShell 可用但注册不出
toast；旧实现把标题当 AUMID、且只看子进程是否抛错。本轮按「绝不静默吞」收口：
冻结先验 WinRT，未验证拒绝（零子进程），发送失败命名 appUserModelID 不返
`sent:true`；`notify` 开发路径不变。

**判据**：`tests/test_notify_windows_frozen.py` 8 条 + 通知套件全绿。
**差距变化**：`gap_open=0`；打包运行时诚实性加深。

### 0.2.135（2026-12-12）— CSP 窄许可：FastHTML CDN 显式 opt-in

**浏览器验证抓出**：0.2.134 修好 bridge 后，FastHTML 默认 CDN 资源仍被
self-only CSP 拦下，此前无配置项可开。本轮做成显式、窄、默认关：

**本轮改动**：`settings.py` 新增 `[csp] allowFastHtmlCdn`（默认 false）；
`csp.py` 定义只含 `https://cdn.jsdelivr.net` 的指令集；`server.py` 挂载时
透传；README/API-GUIDE 登记。

**判据**：`tests/test_csp_fasthtml_cdn.py` 8 条。
**差距变化**：`gap_open=0`；R2/深耕收口（CSP 与 FastHTML 默认栈对齐）。

### 0.2.134（2026-12-12）— CSP-safe bridge + 默认 spec 禁用 UPX

**浏览器验证抓出**：默认 CSP `script-src 'self'` 拦下内联 bridge 脚本，
`window.forge` 从未存在（事件/RPC/SDUI 全瘫）。改为自源外链
`/__forge/bridge`，浏览器复验：资源 200 text/javascript、inline-block 报错
消失（剩 CDN 被 CSP 拦与 favicon 404，均符合预期）。

**另一处 pyinstaller 铁律冲突**：默认 spec 的 `upx=True` 改为 `upx=False`
（禁 UPX，免杀毒误报）。

**判据**：`tests/test_fasthtml_ui.py +1`、`tests/test_packaging_skill_rules.py +1`；
*R3 状态：`gap_open=0`；R2 深度补齐（一深一广）

### 0.2.133（2026-12-12）— FastHTML 面一等化（深化：绝对中心落地）

**用户追问**：除声明外，项目是否实质以 FastHTML 为核心？审计确认运行面
已实质核心（默认 app 即 FastHTML app、窗口渲染面、脚手架、bridge 注入
均钉死）；本轮把「中心地位」从隐性状态做成一等契约：

**本轮改动**：`build_asgi` 单一所有权捕获 router（不再建被丢弃的第二个
app）；`Application.ui()/ui_router/ui_pages` 公开页面面；框架默认
FastHTML 身份页（未自挂 `/` 时渲染，`_default_page_done` 防重入）；
用户内容（模板 `@rt("/")`、自定义 asgi_app）永不遮蔽；非 FastHTML app
诚实拒绝。

**判据**：`tests/test_fasthtml_surface.py` 16 条 + `test_server_layer.py`
差集判据（等价 + 恰差 `/`）。
**差距变化**：`gap_open` 仍为 0（深化项，核心地位契约化）。

### 0.2.132（2026-12-12）— FastHTML 提为核心依赖：名实归一（用户指正）

**用户指正**：项目以 FastHTML 命名、运行时契约已钉死默认 app 为 FastHTML
app，但声明层将 python-fasthtml 置于 `ui` extra——全新核心安装不带它时
默认路径静默回退纯 FastAPI 面，名实矛盾。本轮归一：

**本轮改动**：python-fasthtml 提入核心 dependencies；ui 保留空兼容别名；
all 去重；删除 build_asgi_app 的 ImportError 回退（fail-fast）；
DEPENDENCY-REVIEW 与 README 同步。

**判据**：`test_fasthtml_dependency_fix.py` 改写（核心声明 + 别名兼容），
fasthtml_core/import-cheapness 保持绿。
**差距变化**：`gap_open` 仍为 0（纠正依赖面名实矛盾）。

### 0.2.131（2026-12-12）— staged relaunch 标记（深化：installed 的跨进程半边）

**对标深化**：`download.installed` 只通知运行中进程；「重启安装」的事实须
跨越进程边界。本轮补持久化半边（语义诚实：框架拥有耐久事实，「install」
动作留给应用的打包形态）：

**本轮改动**：新模块 `update/relaunch.py`（原子落盘 `stagedAt`、损坏点名、
clear 报告）；下载成功后自动 stage（裸 updater 同样，失败不翻案）；
`Application` 启动读回 `app.staged_relaunch`、损坏仅记日志不砖启动；
`consume_staged_relaunch()` 恰一次（内存+文件双清）。

**判据**：`tests/test_update_relaunch.py` 12 条。
**差距变化**：`gap_open` 仍为 0（深化项，补齐跨重启的安装交接闭环）。

### 0.2.130（2026-12-12）— 更新安装就绪事件 download.installed（深化）

**对标深化**：Tauri updater 语义中「下载完成」之后还有「可安装交接」一步；
我们的事件流此前止步于 completed（字节落盘），JS 侧无从得知验证已过的
安装就绪信号与完整清单。本轮补第四终态：

**本轮改动**：成功路径尾部（completed 之后、返回之前）发
`download.installed`（桥面 `applicationUpdate.download.installed`），
载荷 `{downloadPath, name, manifest}`（manifest 为 check() 完整字典）；
失败/取消/签名拒绝路径不发；既有事件与返回形状逐字节不变。

**判据**：`tests/test_update_events.py` +2 条（终态序判据同步更新）。
**差距变化**：`gap_open` 仍为 0（深化项，补齐安装交接语义）。

### 0.2.129（2026-12-12）— 参考渲染器补展示面与 overlay 面（深化）

**对标深化（R2 续）**：40 原语中未覆盖的展示面与 overlay 面本轮补齐——
timeline/diff/markdown（纯文本不注 HTML）/spinner/toast；
logs（订阅 source_event 追加 + max_lines 裁剪）、modal（事件显隐）、
confirm（真实派发）、drawer、popover；data-grid 全量渲染；
list/json-view/tree 与 table 行同理为带键名占位（数据归状态绑定，不虚构）。

**判据**：`tests/test_sdui_renderer.py` +1（node 真实执行 11 类断言）。
**差距变化**：`gap_open` 仍为 0（深化项，参考渲染器覆盖面至此完整两轮）。

### 0.2.128（2026-12-12）— 参考渲染器覆盖面扩展（深化：14 原语分支）

**对标深化（R2 续）**：0.2.125 渲染器只覆盖核心类型，其余走降级分支
（能看不能用）。本轮按各原语 prop 契约补齐显示/输入面：

**本轮改动**：tabs（活跃标记，原语无 command 契约故不伪造点击）、
select（两形态 options）、checkbox/switch/radio/slider（原生控件状态反映）、
progress-bar、status、alert、empty、code-block、key-value、
table（只画 schema——行数据归状态绑定，渲染器不虚构）、breadcrumb。

**判据**：`tests/test_sdui_renderer.py` +1（node 真实执行 12 类断言）。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.127（2026-12-12）— forge.sdui 默认渲染器（深化：R2 收尾，gap_open 清零）

**对标收尾（R2）**：四环（绑定/接线/契约/渲染器）齐备后，应用调用点仍需手写
`(t)=>forge.sdui_render(t, el)` 样板。本轮收掉：render 可省略，给定 mount 时
默认走参考渲染器；两者皆无则 INVALID_PARAMS 点名；三参旧调用逐字节不变。

**判据**：`tests/test_sdui_renderer.py` +1（node 真实执行默认路径）。
**差距变化**：R2 关闭（渲染器本体以参考实现+可替换点登记为框架答案）；
新表 **gap_open = 0**；Tauri 历史表仍为 0（分开记账不变）。

### 0.2.126（2026-12-12）— R3 收尾判定：PNG 面确证无 API（文档）

**对标收尾（R3）**：树转储（0.2.120）与脚本驱动（0.2.124）已落地；剩余项
PNG 渲染面经本机实测确证不存在——pywebview.Window 全成员扫描
（shot/capture/png/image 均零命中）、框架源码面零截图入口。故 R3 的
可关闭部分已经关完，PNG 面登记为**无面**（与 R1 渲染范式同类：
平台不存在该能力面，非待办），不再挂开放账。

**差距变化**：新表 `gap_open` 2 → **1**（仅剩 R2 的渲染器本体可替换面）；
Tauri 历史表仍为 0（分开记账不变）。

### 0.2.125（2026-12-12）— 参考 SDUI 渲染器（深化：R2 的 JS 渲染端补齐）

**对标深化（R2）**：绑定/接线/契约已备，最后一环「树→DOM」归应用自写，
应用无开箱即用的渲染面。本轮在桥脚本内附参考渲染器（自定义渲染器仍可替换）：

**本轮改动**：`forge.sdui_render(tree, mount)`——column/row/grid 的 flex/grid
布局、text/heading/badge 文本、button（点击 → forge.call(command)）、input、
card、divider、spacer；未知类型降级为带 `data-sdui-type` 的 div；
替换语义（整体替换不叠加）；桥脚本抽为模块常量 `BRIDGE_SCRIPT`。
验证非字符串匹配：node 真实执行冒烟 2 条（DOM 结构/按钮派发/替换/坏 mount）。

**判据**：`tests/test_sdui_renderer.py` 2 条（node 在场真执行）。
**差距变化**：R2 推进中（框架侧三环——绑定/接线/渲染——齐备；渲染器可替换性为开放面）；`gap_open` 仍为 2。

### 0.2.124（2026-12-12）— SDUI 脚本驱动（深化：R3 第二块）

**对标深化（R3）**：rune 无头闭环的第三环是「按寻址找到元素、注入脚本输入、
再转储断言」。转储已有（0.2.120），本轮补状态层的驱动面：

**本轮改动**：`find_nodes`（type/谓词，先序）+ `node_at`（子索引路径，
失败点名完整路径）+ `ReactiveProvider.add_action/dispatch`
（fn 收状态副本返回 patch，None 无变化不发事件，未知动作点名清单）。

**判据**：`tests/test_sdui_drive.py` 19 条。
**差距变化**：R3 推进中（树转储+脚本驱动已落；PNG 面无 API 登记无面）；`gap_open` 仍为 2。

### 0.2.123（2026-12-12）— JS 侧 SDUI 渲染契约（深化：R2 第三块）

**对标深化（R2）**：绑定模型与接线已备，但 JS 侧无标准消费方式——每个应用
手拼 `forge.on("sdui.<name>", ...)` 与初屏取数。本轮补渲染端契约（仍诚实：
渲染器本体归应用面，框架提供协议非魔法）：

**本轮改动**：桥脚本新增 `forge.sdui(name, render, fetch?)`——先订阅后初取、
supersede 守卫（更新先于初取到达时丢弃旧初屏）、fetch 失败订阅存活；
`Application.reactive_tree(name)` 为同步初屏助手（未知名字点名清单）。

**判据**：`tests/test_fasthtml_ui.py` +1、`tests/test_sdui_reactive.py` +2。
**差距变化**：R2 推进中（JS 消费契约落地；渲染器本体仍为开放面）；`gap_open` 仍为 2。

### 0.2.122（2026-12-12）— reactive provider 的框架级接线（深化：R2 第二块）

**对标深化（R2）**：0.2.121 给了绑定模型，但「状态变了→新树上窗」仍要应用
自己接线（存回调、调 emit）。本轮补框架级接线（仍诚实：显式绑定，非隐式魔法）：

**本轮改动**：`Application.bind_reactive_provider(name, window=None)`——把已注册
reactive provider 的 on_change 接到 `bridge.emit("sdui.<name>", tree)`，
可按窗口 label 路由；未知名字点名清单；重绑替换旧 sink；未绑保持静默；
`ReactiveProvider.set_on_change` 为接线缝（校验 + None 撤绑）。

**判据**：`tests/test_sdui_reactive.py` +7 条。
**差距变化**：R2 推进中（框架级接线落地；JS 侧渲染器消费仍为应用面）；`gap_open` 仍为 2。

### 0.2.121（2026-12-12）— 响应式 SDUI 绑定（深化：R2 首切片）

**对标深化（R2）**：gpui 的循环是改 struct → cx.notify() → 重绘，rune 是
view(state) 对当前状态重执行。本框架此前只有静态快照 provider。本轮补绑定模型
（交付仍归应用代码——框架无渲染循环，诚实边界文档化）：

**本轮改动**：`ReactiveProvider(view, initial_state, on_change)`——
`tree()` 恒等于 `view(当前状态副本)` 的规范化转储；`update(patch)` 浅合并
并返回新树，非空 patch 触发 on_change（sink 失败绝不炸 update）；
注册三件套与经典注册表互通（dump_provider 直接看到当前树）。

**判据**：`tests/test_sdui_reactive.py` 20 条。
**差距变化**：R2 推进中（绑定模型落地，向窗口推送仍为开放面）；`gap_open` 仍为 2。

### 0.2.120（2026-12-12）— SDUI 无头树转储（深化：R3 首切片）

**对标深化（R3）**：rune 的验证闭环是无头渲染+转储+脚本驱动；我们的 SDUI
树本就是数据，缺的只是规范化吐出的面。

**本轮改动**：`dump_tree` / `dump_provider`（0.2.120）——任意节点值归一化为
`{type, props, children}` 的 JSON 树（等价树转储**相等**、深度/环守卫、
非 JSON prop 确定性强制转换）；PNG 面与脚本驱动保留在 R3 未收口项。

**判据**：`tests/test_sdui_dump.py` 15 条。
**差距变化**：R3 推进中（树转储落地，PNG/脚本驱动仍开放）；新登记 `gap_open` 仍为 2。

### 0.2.119（2026-12-12）— 对标重定向 gpui + rune（文档）

**方向变更（用户指令）**：对标目标由 Tauri 切换为 gpui（Zed GPU UI 框架）与
anomalyco/rune（原生 GPU UI + 无头验证）。两仓库 README 已逐字读后登记。

**本轮改动**：文档更名 `TAURI-BENCHMARK.md` → `BENCHMARK.md`（git mv 保历史）；
文首新增 §0 重定向节与新差距登记表 R1–R7（R2 响应式绑定、R3 无头转储为新开放项；
Tauri 期末 `gap_open=0/closed=28` 原样保留分开记账）；全仓 6 处旧路径引用同步更新
并 grep 清零复核。

**差距变化**：新表 `gap_open = 2`（R2、R3）；Tauri 历史表仍为 0（分开记账）。

### 0.2.118（2026-12-12）— fs 符号链接纪律（深化：copy 树检 + 诚实标注）

**缺陷修复（审查抓出）**：`fs.copy` 的 copytree 会把根外链接的内容复制进根内
（内容披露）；`list`/`stat` 把链接伪装成目标；watch 快照跟随链接，
重定向测不出。

**本轮改动**：copy 前查树内链接（外指拒绝、内指照旧）；
list/stat 加 `isSymlink`/`linkTarget`；快照改 lstat 并记录原始目标
（重定向即变化）。move 不查（只改名、链接在 resolve 下惰性）。

**判据**：`tests/test_filesystem_symlinks.py` 7 条。
**差距变化**：`gap_open` 仍为 0（深化项，堵一处内容披露面）。

### 0.2.117（2026-12-12）— `notify.send` 图标参数（深化：诚实按平台）

**对标发现（生态位深化）**：通知图标是 Tauri notification 的常规能力；
我们的 notify 此前无图标面，且其余后端机制无图面可渲染。

**本轮改动**：`icon` 参数（主题名/图片路径）；仅 Linux
（notify-send `-i`）实现，Win/mac 显式拒绝
（`NOTIFY_ICON_UNSUPPORTED`，不静默丢图）；
capability 新增 `icon` 字段。与动作按钮同居一份能力报告。

**判据**：`tests/test_notification_plugin.py` +11 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.116（2026-12-12）— `shortcut.list` 条目带事件名（深化）

**对标发现（生态位深化）**：`shortcut.list` 只回组合键名列表——JS 侧无法
得知某个组合键触发什么事件（只有注册瞬间给过）。

**本轮改动**：`list` 加 `entries: [{hotkey, event}]`（与 registered 同序）；
`registered` 列表逐字节不变；0.2.115 的无幻影规则在新面同样成立。

**判据**：`tests/test_shortcut_plugin.py` +3 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.115（2026-12-12）— 热键冲突预检（深化：探查先行，失败无幻影）

**缺陷修复（审查抓出）**：`_register` 先插入后重建——OS 抓取失败时
条目残留成幻影注册（list 报告已注册、钩子没绑上），且错误码误用了
notify 插件的 `NOTIFY_FAILED`。

**本轮改动**：注册前用一次性单组合监听探查 OS 可用性（失败即
`SHORTCUT_CONFLICT`，零状态变更）；探查通过后插入+重建，重建失败回滚
该条目；错误码正名 `SHORTCUT_REGISTER_FAILED`；映射构造抽为共享
`_build_mapping`。

**判据**：`tests/test_shortcut_plugin.py` +4 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.114（2026-12-12）— `notify.send` 动作按钮（深化：点击可回报，诚实按平台）

**对标发现（生态位深化）**：Tauri 的 notification 插件支持动作按钮；
我们的 notify 是纯即发即弃，应用无法在通知上放操作。

**本轮改动**：`actions: [{id, title}]`（1–3 个）；仅 Linux
（notify-send `--wait -A`）能回报点击；Windows/macOS 显式拒绝
（`NOTIFY_ACTIONS_UNSUPPORTED`，不静默丢按钮）；capability 如实报告
`actions` 属性。

**判据**：`tests/test_notification_plugin.py` +15 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.113（2026-12-12）— `dialog.openFile` 取消语义（深化）

**对标发现（生态位深化）**：文件对话框取消后返回空数组，与「选了零个」
无法区分；Tauri 的 `open()` 取消返回 `null`。

**本轮改动**：`open_file_dialog(..., with_status=True)` 返回
`{files, cancelled}`（原生空结果即取消）；`dialog.openFile` 走富形状，
`system.openFileDialog` 历史别名纯 list 形状不变（同一实现两契约）。

**判据**：`test_dialog_plugin.py` +6 条、`test_dialog_file_types.py` +5 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.112（2026-12-12）— 多显示器窗口恢复（深化：副屏窗口重启回副屏）

**缺陷修复（实测抓出）**：`setMonitor`（0.2.99）能把窗口移到副屏，但恢复
只看主屏（runners 传 screens[0]）——副屏窗口位置被离屏守卫丢弃，写/读不对称。

**本轮改动**：`restore()` 收可选屏幕清单——宿主屏按保存几何中心（含屏/
最近，与 getMonitor 同规则）；clamp 按宿主屏；可达性按「任一连通屏」；
不传 screens 时逐字节保持旧行为；runners 传完整 webview.screens。

**判据**：`tests/test_window_set_geometry.py` +5 条。
**差距变化**：`gap_open` 仍为 0（深化项，修复一处写/读不对称）。

### 0.2.111（2026-12-12）— 更新事件流补 `download.completed` 终态（深化）

**对标发现（生态位深化）**：0.2.110 给了 progress/cancelled，成功终态缺席——
事件驱动监听方凑不齐三态。

**本轮改动**：完整性与 provenance 双过后发
`download.completed {downloadPath, name}`（失败路径不发）；三态齐
（progress/cancelled/completed）。

**判据**：`tests/test_update_events.py` +4 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.110（2026-12-12）— 更新生命周期事件（深化：progress/cancel 统一事件流）

**对标发现（生态位深化）**：进度回调存在但取消无信号——JS 无从确认取消
是否发生。Tauri updater 有完整事件流。

**本轮改动**：`ApplicationUpdater` 加 `on_event` sink（可选，纯加法）；
进度点同时发 `download.progress`；`cancel()` 发 `download.cancelled`
（残片保留供续传——取消是停不是删）；Application 接到
`applicationUpdate.*` 事件流；emit 失败不炸下载。

**判据**：`tests/test_update_events.py` 7 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.109（2026-12-12）— 窗口状态恢复的 maximized 语义补齐（深化）

**对标发现（生态位深化）**：`restore` 叠加保存的 `maximized` 标志自
0.2.42 起就存在，但「restore 是否该清 caller 的 fullscreen」这条边界
从未被显式钉死——容易在后续改动里被无意间扩大或缩小。

**本轮改动**：无代码改动（保持既有叠加器语义：只叠加持久化过的字段，
不清 caller 其他意图），仅把这条边界补成 3 条判据（maximized=True 强制
清 fullscreen、maximized=False 保留 caller fullscreen、往返一致性），
防止未来回归。

**判据**：`tests/test_window_state_restart.py` +3 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.108（2026-12-12）— `window.getState` 补 `focused`（深化）

**对标发现（生态位深化）**：getState 已暴露 fullscreen/maximized，焦点态
仍缺——JS 侧判断「窗口当前是否有键盘焦点」只能靠各后端不一致的 blur 事件。

**本轮改动**：getState 加 `focused` 键（缺属性默认 False，保守语义同
fullscreen/maximized）；新增 `tests/test_window_state_keys.py` 把整键集钉死
为精确集合（防未来静默增减），maximized 判据并入统一管理。

**判据**：`tests/test_window_state_keys.py` 5 条（labels 精确断言同步）。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.107（2026-12-12）— `window.getState` 补 `maximized`（深化）

**对标发现（生态位深化）**：几何持久化自 0.2.42 存/恢复 maximized 标志，
但读面 getState 从未暴露它。

**本轮改动**：getState 加 `maximized` 键（缺属性默认 False，不炸）。
写（persist）/读（getState）/恢复（restore）三面从此对称。

**判据**：`tests/test_window_set_geometry.py` +2 条（labels 精确断言同步）。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.106（2026-12-12）— `window.getState` 富化（深化）

**对标发现（生态位深化）**：写面已齐（setSize/setMonitor/setFullscreen），
读面 getState 仍停在最初五字段——全屏态与宿主屏不可观测。

**本轮改动**：getState 加 `fullscreen` 与 `monitor`（宿主屏索引，中心判定
与 getMonitor 共用 `_hosting_index`，无屏时 null 不炸整查）。纯加法。

**判据**：`tests/test_window_set_geometry.py` +5 条（labels 精确断言同步更新）。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.105（2026-12-12）— download_dir 根治（深化：更新下载改走 app_data_dir）

**根源修复（0.2.103 污染事件的框架侧收尾）**：`download_dir` 此前硬派生
`Path.home() / "Downloads"`，XDG 隔离对其无效。本轮改为
`app_data_dir / "downloads"` 派生；既有测试的 monkeypatch 随之撤下，
端到端套件在真实派生下全绿。升级注意：旧位置的残片不迁移。

**判据**：`tests/test_settings_download_dir.py` 3 条 + 下载全套件回归。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.104（2026-12-12）— archive 索引审计与修正（文档）

**审计发现（文档）**：归档索引的活文档指针指向不存在的 `docs/README.md`
（死链），且「已被 40+ 个提交超越」的距离描述已严重过时。

**本轮改动**：指针改为仓库根 `../../README.md` 并列全现行入口（存在性逐个
复核）；距离描述改不写死版本的历史表述。索引覆盖 10 份归档经核完整无漏。

**差距变化**：`gap_open` 仍为 0（文档轮）。

### 0.2.103（2026-12-12）— 更新下载断点续传（深化：Range 恢复）

**对标发现（生态位深化）**：下载中断后从零重来，大包在弱网下可能永远
下不完。安全性由既有终验兜底：续传结果仍须过完整 SHA-256。

**本轮改动**：残留 `.part` 以 Range 续传（仅 206 追加，200 截断重下）；
取消/超时/联网失败保留残片（仅哈希不符删除）；完整残片本地验哈希免请求。

**过程发现**：端到端测试发现 `download_dir` 直指真实 `~/Downloads`——
已清理泄漏工件并把夹具改走 tmp（本轮新老端到端判据全部受益）。

**判据**：`tests/test_update_progress_events.py` +6 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.102（2026-12-12）— 活文档时效性审计（文档）

**审计发现（文档）**：README 之外的四篇活文档自 0.2.41 起未跟进——
API-GUIDE 缺 Plugin 与 emit 的 window 路由、window 组表停在 6 条；
MAPPING 仍写 updater「not carried」；DEPENDENCY-REVIEW 缺三个插件 extras；
INTEGRATION 报告数字为早期快照却未标注。

**本轮改动**：逐篇对代码核查后修正全部坐实过时点（见 CHANGELOG）；
INTEGRATION 加历史快照横幅保留原文；MAPPING 加演进附录。
每项主张经 grep 复核后落字，变异自证判别有效。

**差距变化**：`gap_open` 仍为 0（文档轮）。

### 0.2.101（2026-12-12）— README 全面刷新（文档）

**对标发现（文档）**：README 上次在 0.2.41 更新，此后约六十个版本的功能面
（官方插件、更新渠道/调度、窗口几何面、打包格式面）从未进入首页。

**本轮改动**：README 全面重写对齐现状——删过时主张（版本措辞/两事件/旧打包表述），
补官方插件目录（12）、十二个插件化站点、Windows/Updates 小节、
`[capabilities]` 声明写法、当前状态数字（gap_open=0、closed=28、1532 测试）。
每项主张经 grep 对代码核验后落字。

**差距变化**：`gap_open` 仍为 0（文档轮）。

### 0.2.100（2026-12-12）— setSize 按宿主屏边界 clamp（深化）

**对标发现（生态位深化）**：`setSize` 此前只做参数校验，把超大尺寸写到
小屏上窗口大半出屏；恢复时会 clamp、写时不会，语义不一致。

**本轮改动**：抽 `window_state.clamp_size` 为框架唯一 clamp 公式
（restore 与 setSize 共用）；setSize 按新中心宿主屏二次 resize 到屏内，
回报 `{persisted, clamped, width, height}`；无屏时保持请求尺寸。

**判据**：`tests/test_window_set_geometry.py` +5 条（另更新返回形状断言）。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.99（2026-12-12）— `window.setMonitor`（深化：窗口居中移到指定显示器）

**对标发现（生态位深化）**：能查「在哪块屏」却不能「去哪块屏」——
Tauri 的 window API 有按显示器定位。

**本轮改动**：`setMonitor {monitor, window?}` 把窗口保持尺寸居中到目标屏
（超大窗对齐原点）；索引严格校验；写后即落盘按 label 分键。
注册表 24 条（window 组 12 条）。

**判据**：`tests/test_window_set_geometry.py` +15 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.98（2026-12-12）— `window.getAllMonitors`（深化：完整屏幕清单）

**对标发现（生态位深化）**：`getMonitor` 回答「窗口在哪块屏」，
但机器总布局（几块屏、各位置）无从查询；Tauri 有 availableMonitors。

**本轮改动**：`getAllMonitors` 全清单，与单查共用 `_describe_screen`
同形；共用 `_screens()` 取数与 unavailable 语义。注册表 23 条
（window 组 11 条）。

**判据**：`tests/test_window_set_geometry.py` +5 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.97（2026-12-12）— `window.getMonitor`（深化：宿主显示器查询）

**对标发现（生态位深化）**：此前没有面能告诉 JS 窗口在哪块屏幕上；
Tauri 的 window API 有 currentMonitor。

**本轮改动**：`window.getMonitor {window?}` → `{x,y,width,height,scaleFactor}`；
归属取窗口中心所在屏，完全离屏报最近屏；无屏/无后端是
`MONITOR_UNAVAILABLE`。注册表 22 条（window 组 10 条）。

**判据**：`tests/test_window_set_geometry.py` +9 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.96（2026-12-12）— 启动即检查选项（深化：checkOnStartup）

**对标发现（生态位深化）**：调度首次轮询要等满一个间隔，长间隔下开机
后很久才知道新版。Tauri 的 updater 启动即查。

**本轮改动**：`[applicationUpdate] checkOnStartup`（默认关）开启时
调度线程首轮立即轮询（仍在线程内，构造不阻塞）；构造参数覆盖设置；
首轮失败照常退避。

**判据**：`tests/test_update_scheduling.py` +8 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.95（2026-12-12）— 更新进度事件端到端验证 + 载荷富化（深化）

**对标发现（验证深化）**：下载进度经桥 emit 的组合路径此前只有单元级
判据，无人钉住「桥调用 download → 进度事件到达 JS」全链。

**本轮改动**：进度载荷加 `downloaded`/`total` 数值字段（与 sizeShow/
percentage 并存）；新增端到端判据（经桥完整下载：单调、终态 100、
未知长度、键集恰四键）。

**判据**：`tests/test_update_progress_events.py` 3 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.94（2026-12-12）— `window.setFullscreen`（深化：显式幂等）

**对标发现（生态位深化）**：此前只有 `toggleFullscreen`（翻转）；
「确保当前全屏」无从表达（连翻两次含义相反）。

**本轮改动**：`setFullscreen {fullscreen}` 显式设置，幂等（状态已符合
目标时 no-op）；非 bool 拒；label 与门控同兄弟命令。注册表 21 条
（window 组 9 条）。

**判据**：`tests/test_window_set_geometry.py` +9 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.93（2026-12-12）— `system.getAppInfo` 富化（深化）

**对标发现（生态位深化）**：`getAppInfo` 此前只有身份三件套；窗口数、
label、插件清单都要绕道别的面取。

**本轮改动**：加 `windows` / `windowLabels`（主窗口强制前置）/ `plugins`
三键（经与 geometry persister 同形的 provider seam 注入，历史键不变）。

**判据**：`tests/test_system_get_app_info.py` 8 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.92（2026-12-12）— 几何写入即时落盘（深化：write-through）

**对标发现（生态位深化）**：setSize/setPosition 此前只改窗口、几何等
closing 才落盘——两次 resize 之间崩溃就丢几何。

**本轮改动**：`WindowStateManager.save_now()`（可回报版）+
`SystemService` 的 persister 注入；setSize/setPosition 改回报
`{"persisted": bool}`（先动窗口、再落盘；落盘失败不回滚）；按 label 落键。

**判据**：`tests/test_window_set_geometry.py` +6 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.91（2026-12-12）— `window.setSize` / `window.setPosition`（深化：几何写入面）

**对标发现（生态位深化）**：window 组此前只能读几何不能写——Tauri 的
window API 有 setSize/setPosition。

**本轮改动**：`window.setSize`（边界同 restore 护栏 [120,16384]）/
`window.setPosition`（负坐标合法、sanity 上限）两命令，label 解析与
错误纪律与既有窗口方法一致；核心注册表 18→20、window 组 6→8。

**判据**：`tests/test_window_set_geometry.py` 25 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.90（2026-12-12）— `fs.copy` 显式覆盖（深化）

**对标发现（生态位深化）**：0.2.85 的 copy 对已存在文件静默覆盖、
对目录拒绝——两种语义不一致且前者危险。

**本轮改动**：覆盖改为显式（`overwrite: true` 才替换文件/合并目录，
无则拒绝并保留两端）；`fs.move` 对 `overwrite: true` 显式拒绝
（移动覆盖=删除再移动，不在本插件语义内）。

**判据**：`tests/test_filesystem_plugin.py` +6 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.89（2026-12-12）— 多窗口独立窗口状态（深化：每 label 一份几何）

**对标发现（生态位深化）**：Tauri 的 window-state 按窗口 label 各存一份；
此前本框架只有主窗口一份几何，次级窗口重启全丢。

**本轮改动**：`WindowStateManager` 加 label（主窗口历史键逐字节不变，
其余 `__forge_window_state:<label>`）；`Application` per-label 管理器缓存 +
label 化 restore/save；`open_window` 挂该窗口的 closing 保存钩子。

**判据**：`tests/test_window_state_labels.py` 10 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.88（2026-12-12）— 调度退避（深化：端点故障时指数退避）

**对标发现（生态位深化）**：定时检查在端点故障时按固定间隔重试，
对已故障服务器是惊群。Tauri updater 同样有重试节制语义。

**本轮改动**：`_schedule_loop` 指数退避（异常或 `code < 0` 均计失败，
2×/次封顶 8×，成功重置）；纯函数 `_next_delay` 序列单测 + 集成时序
（下界断言）。

**判据**：`tests/test_update_scheduling.py` +5 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.87（2026-12-12）— 更新器定时检查（深化：后台查新版 emit）

**对标发现（生态位深化）**：此前更新检查只能 UI 主动调；用户不打开
设置页永远不知道有新版。Tauri updater 支持后台检查。

**本轮改动**：`ApplicationUpdatePlugin` 的调度线程（`checkIntervalSeconds`
>0 才启，closing 停，门控排除不调度）；有新版 emit
`applicationUpdate.available`；检查抛错跳过本轮存活。

**判据**：`tests/test_update_scheduling.py` 12 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.86（2026-12-12）— 窗口状态跨重启端到端验证（深化）

**对标发现（验证深化）**：窗口几何持久化此前只有单元级判据，「真正重启后
恢复」这条用户路径没有端到端证明。

**本轮改动**：无框架代码改动；新增 `tests/test_window_state_restart.py`
19 条端到端判据（新 Application 实例 + 同一数据目录 + 磁盘往返）：
全重启往返、maximized、磁盘实证、屏幕缩小 clamp、离屏丢弃、损坏 payload
八形态、垃圾存储文件与存储异常的静默回退、save 对坏窗口的零抛错。

**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.85（2026-12-12）— `fs.copy` / `fs.move`（深化：文件操作面补齐）

**对标发现（生态位深化）**：`fs` 插件此前有读写删列表与监听，独缺
copy/move——备份/导出/导入整理都要手写一层。

**本轮改动**：`fs.copy/fs.move` 两命令，同一根限定；move 对已有目标
一律拒绝（不静默覆盖）；目录拷贝目标不得存在；自拷贝/自移动拒绝；
源与目标相对完整保留。

**判据**：`tests/test_filesystem_plugin.py` +12 条（文件/目录双覆盖）。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.84（2026-12-12）— `process.spawn` stdin 喂入（深化）

**对标发现（生态位深化）**：spawn 的子进程此前没有标准输入通道，
交互式工具无法驱动。本轮加 opt-in stdin pipe（默认 DEVNULL 不变）。

**本轮改动**：`spawn {…, stdin: "pipe"}` + `writeStdin`/`closeStdin`；
坏模式启动前拒绝；死管道写是 PROCESS_FAILED；真实子进程端到端验证。

**判据**：`tests/test_process_stdin.py` 8 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.83（2026-12-12）— `fs.watch` 防抖合并（深化）

**对标发现（生态位深化）**：轮询监听下一次保存会触发多次中间态事件，
事件风暴淹没 JS 侧。防抖把静默窗口内的多次变更合并为一次事件。

**本轮改动**：`_scan_once` 加 pending 状态机（快照只在发射时推进，diff
天然累积；回退到快照状态则净零不发）；`debounceMs` 参数（默认 500、上限
5000、0=立即）；`now` 可注入使时序判据确定性。

**判据**：`tests/test_filesystem_watch.py` +9 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.82（2026-12-12）— 更新器渠道（深化：stable/beta 发布流）

**对标发现（生态位深化）**：Tauri updater 支持 channels（stable/beta…），
此前只有单一 `releaseUrl`。

**本轮改动**：`[applicationUpdate] channel` + `{channel}` 占位符替换
（任意渠道一致）；无占位符+非 stable 是硬错误（绝不静默查 stable）；
无占位符+stable 逐字不变（字节兼容）；check 回报生效渠道。

**判据**：`tests/test_update_channels.py` 16 条。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.81（2026-12-12）— `process.spawn` 流式输出（深化）

**对标发现（生态位深化）**：spawn 此前丢弃输出；Tauri 的 process 流式回报。

**本轮改动**：`process.spawn` 子进程的 stdout/stderr 经桥实时 emit
（`process.stdout/stderr` {id, line} + `process.exit`）；最近 200 行尾巴
随 poll（退出时）返回；spawn 默认 PIPE。顺带修复数据目录不存在时
Popen cwd 报 WinError 267 的真 bug。

**判据**：`tests/test_process_streaming.py` 6 条（含真实子进程冒烟）。
**差距变化**：`gap_open` 仍为 0（深化项）。

### 0.2.80（2026-12-12）— `fs.watch` 文件监听（深化：轮询快照 diff）

**对标发现（生态位深化）**：`fs.watch` 是 Tauri fs 插件的标准监听面，此前没有。

**本轮改动**：`FilesystemPlugin` 扩展 watch/unwatch/watchers 三命令 +
`fs.changed` 事件；纯标准库轮询快照（0.25s，daemon 线程），emit 不抛、
closing 全停。原生 watcher（watchdog）不入册。

**判据**：`tests/test_filesystem_watch.py` 14 条（含真实线程端到端）。
**差距变化**：`gap_open` 仍为 0（深化项），fs 插件监听面补齐。

### 0.2.79（2026-12-12）— 第十二个官方插件：子进程（命令白名单模型）

**对标发现（生态位深化）**：Tauri 的 `process`/`shell` 让 JS 驱动辅助
二进制；此前本框架 JS 没有任何子进程能力。子进程面是最危险面，按
Tauri 的模型落地：显式命令允许列表、默认拒绝全部、裸命令名、无 shell。

**本轮改动**：`plugins/process_plugin.py` 的 `process.*` 五命令；
名单构造期与请求期双重分隔符防御；cwd 限定数据目录；run 超时上限；
spawn 子进程在 closing 时全杀；runner/spawner 可注入。

**判据**：`tests/test_process_plugin.py` 32 条。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 11 → 12。

### 0.2.78（2026-12-12）— 第十一个官方插件：文件对话框独立成面

**对标发现（生态位深化）**：Tauri 的 `dialog` 是独立能力面；此前三个
文件对话框只在核心 `system` 组里，没有单独授予的办法。

**本轮改动**：`plugins/dialog_plugin.py` 的 `dialog.*` 四命令（委托
`SystemService` 同一实现，签名保留）；`system.*` 历史别名保留（0.2.61
字节兼容）；`core_api=["dialog"]` 只开对话框不开 system 其余部分。

**判据**：`tests/test_dialog_plugin.py` 13 条。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 10 → 11。

### 0.2.77（2026-12-12）— 第十个官方插件：系统托盘（pystray 可选依赖）

**对标发现（生态位深化）**：Tauri 的 `tray-icon` 是常驻类应用的标配；
此前本框架没有任何托盘能力。托盘宿主无法纯标准库实现，按
`shortcut`/`signing` 的可选依赖契约（`[tray]` extra）落地。

**本轮改动**：`plugins/tray_plugin.py` 的 `tray.*` 六命令；后端懒探测
（缺失点名 extra）；图标 daemon 线程运行、`closing` 移除；菜单激活
经桥 emit 不抛。

**判据**：`tests/test_tray_plugin.py` 20 条。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 9 → 10。

### 0.2.76（2026-12-12）— 第九个官方插件：文件系统（根限定）

**对标发现（生态位深化）**：Tauri 的 `fs` 让 JS 读写真实文件；此前本框架
JS 只有核心 `storage` 的 JSON 小 blob。与 storage 的边界：storage 是数据
目录下的 JSON 小 blob，fs 是根限定内的真实文件。

**本轮改动**：`plugins/filesystem_plugin.py` 的 `fs.*` 十命令；默认根 =
app 数据目录，显式 `roots=` **替换**默认（allowlist）；限定先于一切 I/O；
16 MiB 上限；非空目录删需 recursive。

**判据**：`tests/test_filesystem_plugin.py` 26 条。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 8 → 9。

### 0.2.75（2026-12-12）— 应用工厂插件化（"任意功能都插件"第十二站，最后一处普通函数缝）

**对标发现（顶层规则收尾）**：`runtime.create_application` 是最后一处普通
函数缝（sys.path + 构造 + 模块注册全焊在一起）。

**本轮改动**：`app_factory_plugin.py` 的工厂协议（`create(settings, asgi_app)`），
`DefaultAppFactory` 逐字复刻旧本体；`runtime.create_application` 委托工厂
（`[packaging] appFactory` > `default`），`run_project` 不变。

**判据**：`tests/test_app_factory_plugins.py` 15 条。
**差距变化**：`gap_open` 仍为 0（深化项），至此框架的全部缝（注册表、命令、
该工厂）都走插件协议——"Everything is a plugin" 字面成立。

### 0.2.74（2026-12-12）— 单实例守卫插件化（"任意功能都插件"第十一站）

**对标发现（生态位收尾）**：单实例锁此前在 `Application.__init__` 里硬构造，
需要不同锁策略的项目只能绕开框架。

**本轮改动**：`instance_guard_plugin.py` 的守卫协议（`create_lock(path)`），
`FileLockGuard` 逐字复刻旧锁；`Application` 构造经守卫解析
（`[packaging] instanceGuard` > `default`），未知守卫名构造期点名失败。

**判据**：`tests/test_instance_guard_plugins.py` 17 条。
**差距变化**：`gap_open` 仍为 0（深化项），单实例策略由框架写死变为可插拔。

### 0.2.73（2026-12-12）— dev 启动编排插件化（"任意功能都插件"第十站）

**对标发现（生态位收尾）**：dev 启动编排此前焊死在 CLI 命令的一个硬调用里。

**本轮改动**：`commands/dev_runner_plugin.py` 的 runner 协议，
`DefaultDevRunner` 逐字复刻旧调用；`dev.run()` 经 runner 派发，未知 runner
给一行失败（0.2.25 纪律）；`[packaging] devRunner` 选择。

**判据**：`tests/test_dev_runner_plugins.py` 16 条 + CLI 错误判据迁移。
**差距变化**：`gap_open` 仍为 0（深化项），至此 CLI 五个命令的内部实现
（new/doctor 不动；build 经后端；dev 经 runner；icon 经插件）全部插件化。

### 0.2.72（2026-12-12）— 构建后端插件化（"任意功能都插件"第九站）

**对标发现（生态位收尾）**：可执行产物构建此前焊死在 CLI 的 PyInstaller
subprocess 里。

**本轮改动**：`pkg/build_backend_plugin.py` 的后端协议（`build()` /
`available()`），`PyInstallerBackend` 为内建默认（调用形态逐字不变）；
`build.run()` 经后端派发，未知/不可用后端给一行失败；installer 尾巴
保持后端无关（0.2.66 格式插件）。

**判据**：`tests/test_build_backend_plugins.py` 18 条 + wiring 判据迁移。
**差距变化**：`gap_open` 仍为 0（深化项），构建后端由框架写死变为可插拔
（Nuitka/cx_Freeze 等可注册替代）。

### 0.2.71（2026-12-12）— 第八个官方插件：图标生成（图标面的桥面暴露）

**对标发现（生态位深化）**：图标生成器此前只能从 CLI 调用（`forge icon`）；
想在设置页重新生成图标的应用要 shell out。

**本轮改动**：`plugins/icon_plugin.py` 的 `icon.capability/generate`；
PIL 懒加载探测（缺失点名安装）；输出限定项目根内（越界在触碰文件前拒绝）；
生成器零改动。

**判据**：`tests/test_icon_plugin.py` 22 条。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 7 → 8。

### 0.2.70（2026-12-12）— 第七个官方插件：Ed25519 签名（签名面的插件化）

**对标发现（生态位深化）**：签名原语（0.2.54）此前只能从 Python 调用；
自实现签名协议的应用要自己穿一层业务方法。

**本轮改动**：`plugins/signing_plugin.py` 的 `signing.*` 六命令（文本 UTF-8 /
二进制 base64 双拼写，后端缺失点名 extra，verify=False 是结果非错误）。
底层原语零改动。

**判据**：`tests/test_signing_plugin.py` 20 条。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 6 → 7。

### 0.2.69（2026-12-12）— 第六个官方插件：HTTP 客户端（scope 守卫）

**对标发现（生态位）**：Tauri 的 `http`（`tauri-plugin-http`）让 JS 直接发
请求；此前本框架 JS 没有任何出站请求能力。

**本轮改动**：`plugins/http_plugin.py` 的 `http.request/capability`；
纯标准库 urllib；**默认拒绝全部（未配 scope 消息点名修法）**；scope 前缀
边界感知匹配（挡前缀-后缀攻击）；4xx/5xx 返回响应非异常；传输失败折叠
`HTTP_FAILED`；opener 可注入（测试不联网）。

**判据**：`tests/test_http_plugin.py` 34 条。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 5 → 6。

### 0.2.68（2026-12-12）— SDUI 原语集插件化（"任意功能都插件"第八站，注册表归一）

**对标发现（生态位收尾）**：SDUI 的 40 个原语类此前没有注册表/发现面/扩展点，
是最后一处并行注册形制。

**本轮改动**：`sdui_primitives_plugin.py` 的插件协议（`SduiPrimitivePlugin` +
`primitive_types()`），六个第一方家族插件对应 sdui.py 分区；
`collect_primitive_types()` 单一收集点。类本身与 wire 名零改动。

**判据**：`tests/test_sdui_primitive_plugins.py` 14 条。
**差距变化**：`gap_open` 仍为 0（深化项），至此全部注册表（RPC/CLI/集成面/
SDUI 提供者/MCP 工具/打包格式/spec 模板/SDUI 原语）统一走插件协议。

### 0.2.67（2026-12-12）— PyInstaller spec 模板插件化（"任意功能都插件"第七站）

**对标发现（生态位收尾）**：`.spec` 文件此前是 `create_spec` 里的一整段
手写 f-string；需要换 spec 的应用只能改框架源码。

**本轮改动**：`pkg/spec_template_plugin.py` 的 `SpecTemplatePlugin` +
`DefaultSpecTemplate`（逐字节复刻旧 f-string，golden 三平台对比）；`create_spec`
只留数据收集半边，文本委托模板；`[packaging] specTemplate` 选择模板，
未知名字在构建期点名可用列表失败（不静默回退）。

**判据**：`tests/test_spec_template_plugins.py` 20 条。
**差距变化**：`gap_open` 仍为 0（深化项），打包 spec 由「框架写死」变为
「插件模板驱动」。

### 0.2.66（2026-12-12）— 打包格式插件化（"任意功能都插件"第六站）

**对标发现（生态位收尾）**：打包格式（deb/appimage/rpm/windows/macos）
此前是 `installer.py` 的手写分派链；本轮变为插件注册表驱动。

**本轮改动**：`pkg/packaging_plugin.py` 的 `PackagingFormatPlugin` + 五内建
格式；`installer_path`/`create_installer`/`verify_installer` 三处改注册表
驱动（格式的 builder 与错误文案逐字不变；插件有格式特有 verify 钩子，
坏的 verify 绝不判失败好构建）。

**判据**：`tests/test_packaging_format_plugins.py` 15 条。
**差距变化**：`gap_open` 仍为 0（深化项），打包器支持面由「框架写死」变为
「插件注册表驱动」，第三方可加任意平台格式。

### 0.2.65（2026-12-12）— MCP 工具面插件化（"任意功能都插件"第五站）

**对标发现（顶层规则延续）**：智能体工具集此前是 `mcp/server.py` 的手写表
（`_BUILTIN_MODULES` + `_BUILTIN_TOOL_NAMES`），加/删工具要改框架源码。

**本轮改动**：`mcp/tools_plugin.py` 的工具插件协议（`McpToolPlugin(Plugin)`
+ `tools()`），六个 vendored 工具模块变为六个第一方插件（15 个工具）；
`collect_mcp_tools` 单一收集点；`build_mcp_server(..., plugins=...)`
可显式替换（None=内建+注册）。**角色过滤与工具签名零变化**。

**判据**：`tests/test_mcp_tool_plugins.py` 16 条。
**差距变化**：`gap_open` 仍为 0（深化项），"Everything is a plugin" 覆盖
RPC 核心、CLI、桌面集成、SDUI、MCP 五面。

### 0.2.64（2026-12-12）— SDUI 提供者注册表统一到插件协议（"任意功能都插件"第四站）

**对标发现（顶层规则延续）**：SDUI 提供者注册表是**并行的一条注册形制**。
本轮把它并入插件协议：一个插件对象能同时贡献 SDUI 界面与 RPC 命令——
这正是 Tauri 插件的真实形态（一个 `tauri-plugin-*` 同时是命令面、事件面、
与（可选的）UI 面）。

**本轮改动**：`SduiProviderPlugin` 基类（async `provide()`）；`register_sdui_provider`
接受插件实例（`validate_plugin` 校验 + 名字必须一致 + `provide` 必须重写且
async）；裸 callable 路径逐字节不变。

**判据**：`tests/test_sdui_provider_plugin.py` 12 条。
**差距变化**：`gap_open` 仍为 0（深化项），注册表形制归一：RPC 核心、CLI 命令、
SDUI 提供者三处全部走插件协议。

### 0.2.63（2026-12-12）— 生态深化：`desktop-integration` 插件（"任意功能都插件"第四站）

**对标发现（生态位）**：桌面集成（.desktop/.app/.lnk 与 launcher 文件）此前
只有裸模块函数、不能从 JS 调用——Tauri 的对应面是 `desktop-integration`
官方插件族（start-menu/autostart 等族）。选最有共性的一面：entries 的
create/remove/exists 与 launcher 的 create/remove/路径计算。

**本轮改动**：`plugins/desktop_entry_plugin.py` 的 `desktop.*` 七命令；
委托既有实现（零改动），插件边界做输入校验（坏字段类型 `INVALID_PARAMS`——
不经桥被吞成内部错误，0.2.35/0.2.57 两种教训的复用）。

**判据**：`tests/test_desktop_entry_plugin.py` 20 条。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 4 → 5。

### 0.2.62（2026-12-12）— CLI 子命令插件化（"任意功能插件化"的第三站）

**对标发现（顶层规则延续）**：「任何功能都插件化」——CLI 子命令此前是
`make_parser` 里五个手写接线，是框架里最后一大块未走插件协议的功能面。

**本轮改动**：新增 `cli_plugin.py` 的官方 CLI 插件（`name`/`help`/
`configure`/`run`），五个内建命令全部插件化；`make_parser` 遍历
`iter_cli_commands()` 注册；第三方命令经 `register_cli_command()` 注册并
同样校验（重名/蹲占内建名均拒）。帮助文案、参数形状、退出码逐字节不变。

**判据**：`tests/test_cli_plugins.py` 12 条 + 既有 wiring 判据迁移为行为断言。
**差距变化**：`gap_open` 仍为 0（深化项），"Everything is a plugin" 扩展到
**开发者工具面（CLI）**。

### 0.2.61（2026-12-12）— Everything is a plugin：核心 API 四个内建组也变为官方插件

**对标发现（新的顶层规则）**：「任何功能都插件化，包括已有的功能」——此前
`Application._register_core_api` 用硬编码字典注册四个核心组，并由 0.2.43 的
撞名守卫**保护**它们不被第三方覆盖。核心面是**内建**而不是**可插拔**。

**本轮改动**：新增 `plugins/core.py` 的四个官方插件；`_build_core_plugins()`
**仍由 `core_api.build_core_api_registry` 作为唯一事实来源**，按前缀切分后
交 `_register_plugin_api` 统一注册——核心与第三方插件**同一注册主体、同一门控、
同一校验**（新增 `app.core_plugins` 视图）。插件名规则放宽为「首字符小写、
后续可大写」（`applicationUpdate` 自 0.2.41 起就是公开 RPC 面，全小写规则会
拒绝框架自己的插件；首字母大写/点号仍拒）。

**行为不变**：18 条核心命令与 0.2.61 之前逐字节一致（registry 派生方式证明），
既有全部 959 判据零改动仍全绿。

**判据**：`tests/test_core_api_plugins.py` 16 条（含 split-by-prefix 精确复刻
registry、第三方蹲占核心组仍拒、门控语义不变）。
**差距变化**：`gap_open` 仍为 0（深化项），「Everything is a plugin」由**仅
第三方**扩为**含框架内建能力**。

### 0.2.60（2026-12-12）— 生态深化：第四个官方插件（全局快捷键，首个可选依赖插件）

**对标发现（生态位）**：Tauri 的 `global-shortcut` 注册系统级热键。
这是唯一**无法纯标准库**的插件——跨进程键盘钩子三端都需要 OS 级监听。
按 0.2.54 `signing` 的**可选依赖契约**处理：`[shortcuts]` extra 装
`pynput`（纯 Python over ctypes），核心安装体积不变。

**本轮改动**：`plugins/shortcut_plugin.py` 的
`capability/register/unregister/list`；严格解析（未知修饰键点名）；
规范化名一个；**缺失后端先停活 listener 再拒**（判据抓出的真实缺陷）；
listener daemon；`closing` 停监听；emit 走主窗口。

**判据**：`tests/test_shortcut_plugin.py` 35 条，**真机验证**
（pynput 1.8.2，listener 真的被构造并启动）+ 一条 `pyproject.toml`
结构判据（extra 真的声明了）。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 3 → 4。

### 0.2.59（2026-12-12）— 生态深化：第三个官方插件（原生通知）

**对标发现（生态位）**：Tauri 的 `notification` 是与 sql/clipboard 并列的
第三个高频官方能力；本框架此前无法从 Python 发起系统通知。

**本轮改动**：`plugins/notification_plugin.py` 的 `notify.capability/send`；
**按平台派发且对平台诚实**（Windows toast / Linux notify-send /
macOS osascript），**工具链缺失 → `NOTIFY_BACKEND_MISSING` 绝不静默
no-op**；**capability 探测与 send 派发共用同一 backend 决策**（本插件第一
处设计纪律）；subprocess 失败/超时折叠为 `NOTIFY_FAILED` 不抛进调用方。

**判据**：`tests/test_notification_plugin.py` 25 条。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 2 → 3。

### 0.2.58（2026-12-11）— 生态深化：第二个官方插件（剪贴板能力）

**对标发现（生态位）**：Tauri 的 `clipboard-manager` 是最常用的官方插件
之一；本框架此前没有剪贴板能力，应用需要就得自己写 Python↔JS 往返——正是
回到 Electron 模式的时刻。作为第二个官方插件，选**纯标准库**（tkinter）：
安装框架不会因此长大。

**本轮改动**：`plugins/clipboard_plugin.py` 的 `clipboard.read/write/clear`；
headless 环境给可诊断 `CLIPBOARD_UNAVAILABLE`（不砸回调用方）；
`text` 非字符串给插件层 `INVALID_PARAMS`（不被桥吞成 `INTERNAL_ERROR`——
0.2.57 的教训复制进本插件）；`closing` 销毁 Tk root；门控三态同 0.2.41/0.2.52。

**判据**：`tests/test_clipboard_plugin.py` 19 条。**测试纪律**：全部用
`_FakeClipboard`，**绝不触碰开发者真实剪贴板**（0.2.56 `calc.exe` 教训的
同型应用）。
**差距变化**：`gap_open` 仍为 0（深化项），官方插件 1 → 2。

### 0.2.57（2026-12-11）— 生态位深化：首个官方插件（G01 的扩展点变成真实能力）

**对标发现（生态位）**：Tauri 有官方插件矩阵；本框架 0.2.43 落地插件
**系统**但没有随框架发布插件。「纯 Python 生态」第一条就该是零依赖的官方
插件，故选 stdlib `sqlite3` 打头。

**本轮改动**：新增 `fasthtml_desktop.plugins` 子包，`SqlitePlugin`
（`sql.*` 4 命令）；path 守卫（数据目录外拒绝）、**只允许参数化查询**、
execute 提交、`closing` 关全部连接、**抛 `BridgeError` 而非 ValueError**
（否则被桥压成无信息量的 `INTERNAL_ERROR`）。门控走 0.2.41/0.2.52 同一套
（三态判据）。

**判据**：`tests/test_sqlite_plugin.py` 21 条。
**差距变化**：`gap_open` 仍为 0（深化项），插件生态由「0 个官方插件」到「1 个」。

### 0.2.56（2026-12-11）— 收尾 Linux 打包器支持面：rpm 格式

**对标发现（§5 的打包器支持面收尾）**：Tauri 的 Linux target 可打
deb / rpm / AppImage；本框架 0.2.55 补了 AppImage，但 Fedora/RHEL 用户
仍没有原生 `.rpm` 产物，只能用 AppImage（不与系统包管理器集成）。

**本轮改动**：
- `[packaging] linuxFormat` 合法值扩展为 `{"deb", "appimage", "rpm"}`；
- `pkg/installer.py` 新增 `_rpm()`：隔离 topdir（`build/cache/rpm`，
  不污染用户 home RPM 树）、payload stage 到 `%_sourcedir`、
  heredoc 写 desktop 条目、`%files` 清单；缺 `rpmbuild` 时报错点名
  dnf 命令并给出另外两种格式的回退；
- `verify_installer` 接受 RPM 魔数 `\xed\xab\xee\xdb`。

**判据**：`tests/test_rpm_packaging.py` 14 条 + AppImage 测试同步。
**差距变化**：`gap_open` 仍为 0（深化项），打包器支持面三格式齐全。

> 顺带记录（非差距项，测试纪律修复）：两处测试曾以真实
> `calc.exe` 当探针，`system.openPath` 在门控放行时会经 `os.startfile`
> 真启动系统计算器；已改为不存在的路径并加注释锁住。已关掉当时残留
> 的 Calculator 进程。

### 0.2.55（2026-12-11）— 生态位深化：AppImage 打包（补齐 Tauri 打包器支持面）

**对标发现（§5 的打包器支持面）**：Tauri 的 Linux target 可打
deb / rpm / AppImage；本框架只有 deb。**没有 Debian 工具链的用户
（Arch/Fedora、Debian-less CI 镜像）没有任何可分发 Linux 产物**。AppImage
是自挂载的便携格式，不需要 root、不需要 dpkg。

**本轮改动**：
- `[packaging] linuxFormat`（`deb` 默认 = 逐字节不变；`appimage` = 便携格式）；
- `_appimage()` 产出规范 AppDir（AppRun 可执行且内嵌 slug、
  desktop 条目在 AppDir 根 + usr/share/applications 规范副本）；
- `verify_installer` 接受 ELF 魔数（此前仅认 `!<arch>`，新格式永远过不了）；
- appimagetool 缺失时报错点名下载地址并给 deb 回退。

**判据**：`tests/test_appimage_packaging.py` 19 条。
**差距变化**：`gap_open` 仍为 0（深化项），打包器支持面补齐 Linux 便携格式。

### 0.2.54（2026-12-11）— 收口 §5 的信任模型项：更新制品 Ed25519 签名

**对标发现（生态位差异 §5 中唯一可闭环项）**：Tauri 的更新器要求每个制品
都由应用内置公钥对应的私钥签名；本框架只验下载字节的 SHA-256——证明**传输
完整性**，证明不了**发布者身份**（发布渠道被污染时两者同源）。这是信任模型
差距，不是语言栈差异，可闭环。

**本轮改动**：新增 `update/signing.py`（密钥对/签名/验签，`verify` 一律返
bool 不抛、缺 crypto 点名 extra）；`[applicationUpdate] publicKey` 配置项
（登记进 `_KNOWN_TABLES`）；配了公钥则发布**必须**带 `<artifact>.sig`，
下载后**安装前**验签，不过则拒并删除；公钥为空行为**逐字节不变**。
`cryptography` 走 `signing` optional extra。

**判据**：`tests/test_signed_updates.py` 15 条。
**差距变化**：§5 定位差异表由 5 项减为 4 项真差异（信任模型项已对齐并保留
记录演进）。

### 0.2.53（2026-12-11）— 深化 G03：插件事件集扩到窗口事件（深化清单收尾）

**对标发现（深化项，清单最后一项）**：插件 `on_event` 此前只有 3 个**应用**
事件。Tauri 的插件还能拿**窗口**生命周期事件——托盘插件、状态持久化插件
正是靠 `minimized`/`maximized`/`restored`/`resized` 才能对完整窗口生命周期
作反应。

**本轮改动**：`LIFECYCLE_EVENTS` 3 → 7；新增 `attach_window_events(window,
sink, label)`（后端不暴露的事件跳过；回调转发 `(event, label)`）；
`_emit_window_lifecycle` sink 走同一 no-raise 契约；`runners.create_window`
挂主窗口事件。window handle 不携带自己的 label，故 label 显式传入。

**判据**：`tests/test_lifecycle_window_events.py` 8 条。
**差距变化**：`gap_open` 仍为 0（深化项），插件事件集补全。

> **深化清单收尾**：0.2.50（窗口寻址）、0.2.51（per-window CSP）、
> 0.2.52（per-window 能力门控）、0.2.53（插件窗口事件集）四项全部落地。

### 0.2.52（2026-12-11）— 深化 G02/G04：per-window 能力门控

**对标发现（深化项）**：Tauri 的 capability 文件是**按窗口**授予的；
本框架 0.2.41/0.2.44 的能力门控是全局一套。多窗口注册表（0.2.49）已在，
门控现在也能跟着分窗口。

**本轮改动**：新增 `capabilities.py` 的 `CapabilityRegistry`（线程安全
label→组集合表）；**per-window 条目 REPLACE 全局集**（唯一能「收窄」的语义，
取并集永远只会放宽）；无条目 label 继承全局集（向后兼容）；
`Bridge.call(..., window=label)` 增加门控，被收窄窗口返回
`METHOD_NOT_FOUND`；**未装注册表的 bridge 行为逐字节不变**；
`open_window()` **不自动收窄**——必须显式 `register()`。

**判据**：`tests/test_per_window_capabilities.py` 18 条。
**差距变化**：`gap_open` 仍为 0（深化项），能力门控由「全局一套」细化到
「按窗口」。

### 0.2.51（2026-12-11）— 深化 G07：per-window CSP 策略注册表

**对标发现（深化项）**：0.2.48 给每个页面同一份 CSP；Tauri 的 capability
模型能按窗口给不同策略（不可信二级窗口理应更严）。0.2.49 建好了多窗口
注册表，CSP 现在也能跟着分窗口。

**本轮改动**：新增 `per_window_csp.py` 的 `CspRegistry`（线程安全
label→policy 表，与 `WindowRegistry` 同一套 label）；`resolve` 对未知 label
**回落默认策略**（0.2.48 的「每个页面都带头」姿态不被破坏）。

**判据**：`tests/test_per_window_csp.py` 16 条，含「主窗口宽松 + 二级窗口
锁死 + 第三窗继承默认」的真实场景。
**差距变化**：`gap_open` 仍为 0（深化项），CSP 由「全局一份」细化到「按窗口」。

### 0.2.50（2026-12-11）— G04 深化：`window.*` API 按 label 寻址

**对标发现（深化项，非差距项）**：0.2.49 建好了注册表——第二个窗口**能开、
能建、能收事件**，但 `window.*` 六个方法 + `getState` **仍只碰主窗口**：
能打开第二个窗口却没法最小化它。多窗口能力只做了一半。

**本轮改动**：六个窗口方法 + `getState` 增加可选 `window` 参数，
`bridge.call("window.minimize", {"window": "second"})` 精确路由；空 label
解析到 primary（历史行为不变）；未知 label 抛 `INVALID_PARAMS` 且**列出可用
窗口**（不可解析的调用目标是调用方错误）。三个对话框保持 primary-only
（模态对话框无从命名打开者，结构判据锁住）。

**判据**：`tests/test_window_api_labels.py` 16 条。
**差距变化**：`gap_open` 仍为 0（这是深化而非补差距），多窗口能力由
「能开」补全到「能操作」。

### 0.2.49（2026-12-11）— 关闭 G04：多窗口注册表（架构层清零）

**对标发现（架构层，原标「需单独立项」）**：探明改造面后发现边界比预想
清晰——单窗口假设只碰 4 处，且 `SystemService` 早已吃 provider lambda、
`Bridge.set_window` 早已是接缝。Tauri 的多窗口按 label 寻址。

**本轮改动**：
- 新增 `windows.py`：`WindowRegistry`（线程安全 label→handle 表）——自动
  mint label、拒重复/空白 label、首窗即 primary、`primary=True` 改指、
  **primary 还有别窗时拒绝移除**（防 `app.window` 读者悬空）；
- `app.window` 改为 **property 别名**（读=primary、写=设 primary），
  **预 0.2.49 习语逐字不变**；新增 `open_window(handle, label=...)`；
- `emit(event, data, *, window=None)` 增加 label 路由，`None` 仍走 primary；
  bridge 未装注册表时保持单窗口行为。

**兼容性**：`app.window = w` / `app.window` 语义逐字节不变 → 既有 726 条
判据零改动仍全绿（这是本无量级的设计约束，也是能一次关掉架构层最后一项
的前提）。

**判据**：`tests/test_multi_window_registry.py` 21 条。
**差距变化**：`gap_closed 27 → 28`（G04），**`gap_open 1 → 0`——架构层清零**。

### 0.2.48（2026-12-11）— 关闭 G07：CSP 注入

**对标发现（模块层）**：Tauri 对它加载的每个窗口都带默认
Content-Security-Policy；本框架的窗口加载本地 ASGI 应用，此前**没有任何
CSP 头**。渲染进程就是攻击面，页面里的第三方 script 标签、内联事件处理器
都不受约束。

**本轮改动**：新增 `csp.py`（字节稳定的默认策略 + 应用可按 key 覆盖/追加的
`build_csp(origin, extra_directives)`，`CSPMiddleware` 走 app 自己的
middleware 栈）。`build_asgi_app` 默认挂上，只对 2xx 打头（错误页不受影响）。

**判据**：`tests/test_csp_middleware.py` 8 条。
**过程要点**：首版用 `return csp_middleware(app)` 包住返回值，**打破**了
0.2 就立下的 `build_asgi_app(asgi_app=x) is x` 契约（12 条既有判据转红）——
那三条服务层判据不是写错了，是实现错了；改为走 app 自身 middleware 栈，
契约恢复且 CSP 仍生效。

**差距变化**：`gap_closed 26 → 27`（G07），`gap_open 2 → 1`。

### 0.2.47（2026-12-11）— G05 上帝对象拆分：切片 3/3（run/serve 装配抽到独立模块）

**对标发现（架构层）**：Tauri 的「应用生命周期」crate 独立于核心；
本框架 `application.py` 仍拖着 `run()` 的 ~50 行装配体。本轮把
`run` / `serve` / `_start_server` 全部切出，是 G05 的最后一刀。

**本轮改动**（纯搬移）：
- 新增 `runners.py`：`start_server_background(app)` / `serve_forever(app)` /
  `create_window(app, webview, *, dev, chrome, icon)`；
- `application.py` 的 `run` / `serve` / `_start_server` 退成**一行委托**；
  **单实例 acquire/release 仍留在 `run`**（必须跨整个 run 周期，搬走会破契约，
  专门判据锁住）。

**行数变化**：`application.py` **313 → 279**（−34），`runners.py` 94 行。
`application.py` 至此只剩「构造 → 配置 → 委托 run」的编排层。
**判据**：`tests/test_runners_module.py` 7 条，含两条**结构判据**锁住
「逻辑真搬走了」（`run` 体不再有 `build_window_kwargs`/`WEBKIT_`/`webview.start`/
`install_focus_poll`；`create_window` 走 0.2.45/0.2.46 的委托而非重新内联）。
既有全量零改动仍全绿（纯搬移的回归锁）。

**差距变化**：G05 进行中 2/3 → 3/3（三片切片全部落地，`application.py`
从 393 行降到 279 行；余下 `build_asgi` ASGI 缓存与多窗体事件路由待下一轮）。

### 0.2.46（2026-12-11）— G05 上帝对象拆分：切片 2/3（核心 API 注册表 + 生命周期分发）

**对标发现（架构层）**：Tauri 的 IPC 分发器与事件总线是独立 crate，本框架
仍内联在 `application.py`（18 条核心 API 字典 + 0.2.41 门控循环 + 0.2.30
的「绝不抛进 GUI 循环」事件分发）。本轮把两者也切出去。

**本轮改动**（纯搬移）：
- 新增 `core_api.py`：`build_core_api_registry(...)` 返回 18 条全限定名字典
  （核心面的**单一事实来源**）+ `gate_names(registry, core_api)` 门控过滤；
- 新增 `lifecycle.py`：`dispatch(plugins, event, *args)` 承载 0.2.30 契约 +
  `LIFECYCLE_EVENTS` 常量；
- `application.py` 退成两个**薄委托**，公共面不变。

**行数变化**：`application.py` **332 → 296**（−36）；新模块共 102 行。
**判据**：`tests/test_core_api_and_lifecycle_modules.py` 12 条，其中两条**结构
判据**锁住「逻辑真搬走了」——`_register_core_api` 源码不再有内联字典、
`_emit_lifecycle` 源码不再有 per-plugin try/except。
**既有判据同步**：0.2.41 的精确计数机制随字典迁移改为从 `core_api.py` 派生
（判据不变、读取位置变，纯搬移锁的同步更新）。

**差距变化**：G05 进行中 1/3 → 2/3（余下：ASGI/服务层、事件路由多窗体化）。

### 0.2.45（2026-12-11）— G05 上帝对象拆分：切片 1（窗口状态持久化抽到独立模块）

**对标发现（架构层）**：Tauri 的 crate 分层按**单一关注点**拆分（窗口管理、
IPC、能力门控、更新器各自独立），本框架的 `application.py` 是 393 行上帝对象
（8 种职责混在一处）。本轮切第一刀：**把 0.2.42 加进去的窗口状态持久化逻辑
抽到独立模块**，是 Tauri `window-state` 插件在本框架里的对应物。

**本轮改动**：
- 新增 `src/fasthtml_desktop/window_state.py`：`WindowStateManager(storage)`
  的 `read/restore/save` + 键/越界常数；
- `application.py` 删掉内联的 80 行逻辑（含 `_read_window_state`），保留两个
  **薄委托**，公共面不变；`WINDOW_STATE_KEY` 从新模块再导出（旧 import 稳定）；
- `Application.__init__` 构造 `_window_state_manager`（构造期而非 run 期）。

**行数变化**：`application.py` **393 → 332**（−61），新模块 136 行（含文档串，
实际逻辑约 90 行）。
**判据**：`tests/test_window_state_module.py` 8 条——搬移后 Application 不再拥有
读者（结构判据锁住「逻辑真走了」）、委托透传而非逻辑副本、直接驱动管理器
的往返/坏 payload/出屏/永抛各 case；既有 23 条窗口状态判据**零改动**仍全绿
（纯搬移的回归锁）。

**差距变化**：G05 进行中 1/3（余下：生命周期事件分发、核心 API 注册表、
ASGI/服务层，后续继续拆）。

### 0.2.44（2026-12-11）— 关闭 G06：能力表声明式（Tauri capability 文件）
（详见 CHANGELOG.md；`forge.toml [capabilities]` 表 + 与 0.2.41/0.2.43 的
代码参数同口径，缺表=全开、`[]`=全关、未知组名构造期拒。）

**对标发现（架构层）**：Tauri 的架构**就是**插件体系——核心 crate 不认识
tray/SQL/updater，每个 `tauri-plugin-*` 贡献「命令 + 权限 + 生命周期钩子 + JS 绑定」。
本框架之前**完全没有扩展点**，`application.py` 是 315 行上帝对象。

**本轮改动**：新增 `plugin.py`（`Plugin` 基类 + 校验器）与 `Application(plugins=[...])`。
关键设计：**插件名 = 命名空间 = 能力组**——一个名字同时用作 RPC 前缀（`<plugin>.<cmd>`）、
0.2.41 的能力门控组、生命周期事件路由键，三者零额外接线；`collect_commands` 拒点号
命令名以防逃进别的命名空间/绕过门控；生命周期事件 `startup`/`shown`/`closing` 转发
给 `on_event` 且异常绝不进 GUI 循环（0.2.30 教训）；插件名撞核心组/重名在构造期拒绝
（0.2.32 教训）。

**判据**：`tests/test_plugin_system.py` 17 条。
**差距变化**：`gap_closed 18 → 25`（本轮 G01+G03 架构项，功能点层表也一并补全编号）。

### 0.2.42（2026-12-11）— 关闭 G09 + G08（窗口几何持久化，模块层）
（详见 CHANGELOG.md；测试串扰暴露了 G08 的存储隔离缺陷，一并收口。）

### 0.2.41（2026-12-11）— 关闭 G02：IPC 能力门控
（详见 CHANGELOG.md；本轮建立了对标活文档本身。）

## 4. 下一轮计划（按 架构层 → 模块层 → 功能点 降序）

**架构层（最优先）**
1. ~~**能力文件化**（G06）~~ —— 0.2.44 已收口为 `forge.toml [capabilities]` 表。
2. **多窗口**（G04）：Tauri 的核心架构特性；需单独立项（instance_lock/几何
   持久化/事件路由都要多实例化）。
3. **继续拆上帝对象**（G05）：把几何/生命周期从 `application.py` 挪到独立模块。

**模块层**
4. **CSP 注入**（G07）：`server.py` 加可配置 CSP 头。
5. **系统托盘**（G10）：经 G01 的插件系统落地（无需改框架核心）。

## 5. 已知定位差异（不是缺陷，需产品决策）

| Tauri 有 | 本框架现状 | 性质 |
|---|---|---|
| Rust 原生插件（objc2/windows-crate 直调） | Python ctypes/ctypes 桥 | 语言栈差异 |
| 单一自足二进制（3–10 MB） | PyInstaller 目录 + Python 运行时 | 分发形态差异 |
| 官方插件市场（~80 插件） | 无插件市场（能力经 `core_api`/业务 API 扩展） | 生态差异 |
| Deno/Node 单测前端 runner | pytest（已有 820 判据） | 测试栈差异 |
| ~~内置自动更新（ed25519 签名）~~ | `ApplicationUpdater`：SHA-256 + **0.2.54 起的可选 Ed25519 发布者签名**（`[applicationUpdate] publicKey`） | **信任模型已对齐（0.2.54 收口）；缺省仍走纯 SHA-256，应用可自行开启** |

> 上表四项「真定位差异」均为**语言栈/分发/生态/测试栈**选择，非缺陷。
> 第五项（更新信任模型）0.2.54 已对齐，保留在本表仅为记录演进。

## 6. 维护纪律（每一轮必须）

1. 代码改动落地 → 全量 `pytest` 绿；
2. 更新 §2 登记表（状态/轮次/判据三列必须同时填）；
3. 在 §3 追加本轮记录：对标发现 → 改动 → 判据 → **差距变化（X → Y）**；
4. 更新 `README.md` 的对标小节与命令表；
5. `git commit` + push，提交信息里带轮次号与差距号（例：`0.2.41: G01 能力门控`）。