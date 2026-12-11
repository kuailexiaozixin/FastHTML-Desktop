# FastHTML-Desktop × Tauri 对标文档

> **定位**：本文件是 FastHTML-Desktop 对标 [Tauri](https://github.com/tauri-apps/tauri) 的**唯一活文档**。
> 每一轮开发都必须回到这里：① 更新差距登记表的状态；② 追加「本轮对标记录」；③ 重算剩余差距项。
> **收口目标**：差距项清零（`gap_open == 0`）。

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

## 2. 差距登记表（活表，每轮更新）

状态：`关闭`（已实现且有判据）/ `进行中` / `开放`。

| # | 差距项 | Tauri 能力 | 状态 | 收口轮次 | 判据/提交 |
|---|---|---|---|---|---|
| G01 | IPC 能力门控：核心 API 全量无条件暴露给窗口内任意 JS | Capability + 命令白名单 | **关闭** | 0.2.41 | `Application(core_api=[...])`，18 条核心 API 分 4 组；`test_core_api_capability.py` 11 判据 |
| G02 | `system.openPath` 无穿越/元字符防护，可启动任意程序/URL | `opener` 插件 + scope 校验 | **关闭** | 0.2.0 / 0.2.17 | 归一化拒 `..`、Windows 元字符白名单、`file://` URI 正确还原；`test_security_open_path.py` + `test_open_path_file_uri.py` |
| G03 | 文件对话框目录参数可穿越 | `dialog` 插件 + scope | **关闭** | 0.2.10 | 三对话框统一 `..` 守卫；`test_system_dialog_traversal.py` |
| G04 | MCP 文件工具路径穿越（读/写/列/搜同一工作区） | `fs` scope | **关闭** | 0.2.4（guard_path） | `mcp_tools/_paths.guard_path` 全面 resolve + `is_relative_to`；`test_functional.py` |
| G05 | 配置文件拼写错误静默失效（数据写去默认位置） | 严格 schema 校验 | **关闭** | 0.2.31 | `_KNOWN_TABLES` 登记表 + 未知键报错；`test_settings_unknown_keys.py` 10 判据 |
| G06 | 更新检查一次网络抖动即失败 | 自动重试 | **关闭** | 0.2.27 | transport 失败重试一次、确定性失败不重试；`test_update_check_retry.py` 5 判据 |
| G07 | 取消下载被当成「下载失败」 | updater cancel 语义 | **关闭** | 0.2.29 | 取消即终态；`test_download_cancel_semantics.py` 4 判据 |
| G08 | 下载进度每 64KB 刷一次 GUI IPC | 进度节流 | **关闭** | 0.2.40 | 250ms 节流 + 100% 必发；`test_download_progress_throttle.py` 5 判据 |
| G09 | 端口占用报成「服务未就绪」，盲等 15s | 可诊断的启动失败 | **关闭** | 0.2.26 | 捕获服务线程异常即报；`test_server_startup_failure.py` 4 判据 |
| G10 | 预期失败（缺 forge.toml / 二次启动）抛 traceback | 友好的 CLI 报错 | **关闭** | 0.2.25 | 一行 `[失败] ...` + 退出码 1；`test_cli_error_handling.py` 5 判据 |
| G11 | 下载大小不可解析时中断整个更新 | 元数据容错 | **关闭** | 0.2.15 | `_as_size` 收敛，大小未知降级为百分比 0；`test_download_size_coercion.py` 20 判据 |
| G12 | 打包缺图标/可执行文件到工具链阶段才报错 | `tauri build` 前置校验 | **关闭** | 0.2.39 | 三条打包路径统一预检；`test_packaging_resource_precheck.py` 5 判据 |
| G13 | JSON 存储键名可注入 `.`/`..`/空 | scope 约束 | **关闭** | 0.2.9 | 键名单行 + 拒 `.`/`..`；`test_storage_review_validation.py` |
| G14 | SDUI provider 重复注册静默覆盖 | 显式注册表 | **关闭** | 0.2.32 | 入参校验 + 重名拒绝；`test_sdui_provider_registry.py` 15 判据 |
| G15 | 核心方法签名绑定失败诊断不可操作 | 可操作的错误 | **关闭** | 0.2.34 | 类构造需参数时给 actionable 报错；`test_register_api_diagnostics.py` 6 判据 |
| G16 | 存储初始化失败杀死 GUI 事件回调 | 失败不崩窗口 | **关闭** | 0.2.30 | `_on_shown` 吞异常记日志；`test_on_shown_storage_failure.py` 3 判据 |
| G17 | 窗口几何重启即丢（Tauri 有 window-state 插件） | `window-state` 持久化 | **关闭** | 0.2.42 | `_save/_restore_window_state` + 屏幕钳制 + 坏 payload 回落；`test_window_state_persistence.py` 23 判据 |
| G18 | `Settings.app_data_dir` 在 Windows 无视 `XDG_DATA_HOME`（测试隔离被破坏） | 存储位置可重定位 | **关闭** | 0.2.42 | 所有平台先认 `XDG_DATA_HOME`（与 `download_dir` 同口径）；由 G17 测试串扰暴露 |

**当前统计**：`gap_open = 0`，`gap_closed = 18`。

> 说明：上表是**已收口**的能力/安全/工程差距。Tauri 仍在能力面上领先的项见 §5
> 「已知定位差异」，那些是**生态位决策**而非缺陷，需产品决策后另行立项。

## 3. 本轮对标记录

### 0.2.42（2026-12-11）— 关闭 G17 + G18：窗口几何持久化（Tauri window-state）

**对标发现**：Tauri 的 `window-state` 插件把用户调整的窗口大小/位置存下、重启
恢复，并钳到当前屏幕。本框架几何每轮都从 `settings.window.*_ratio` 推导——用户
拖大的窗口关掉重开就回默认尺寸。

**本轮改动**（`src/fasthtml_desktop/application.py`）：
- `WINDOW_STATE_KEY = "__forge_window_state"`，存进既有 `JsonStorage`（原子写、
  与 app 数据目录同生命周期）；
- `closing` 事件存几何（`closed` 之后后端可能已不报几何）；`_restore_window_state`
  在 ratio 默认值之上叠加存档：尺寸钳到屏幕、**完全**出屏的坐标丢弃、局部出屏
  保留（标题栏可达）、`maximized` 覆盖 `fullscreen`；
- 损坏/越界 payload **回落默认**（绝不打开 0×0 窗口）；两条路径都不抛
  （closing 必须永远成功、`window=None` / 几何读不到 / 存储只读全兜住）。

**顺带发现并修复**（G18，真实缺陷，由测试串扰暴露）：`Settings.app_data_dir`
在 Windows 只读 `APPDATA`，无视 `XDG_DATA_HOME`——前一个测试存下的窗口状态会
串进后一个测试的「无存档」前提（实测 1024×768 串进 1280×720 断言）。改为
所有平台先认 `XDG_DATA_HOME`（与 `download_dir` 同口径，也是可重定位安装该用的变量）。

**判据**：`tests/test_window_state_persistence.py` 23 条。
**差距变化**：`gap_closed 16 → 18`（G17、G18）。

### 0.2.41（2026-12-11）— 关闭 G01：IPC 能力门控

**对标发现**：Tauri 2.0 的每个 IPC 命令都必须在 capability 文件里显式授予；
FastHTML-Desktop 的 18 个核心 API（`system.*`/`window.*`/`storage.*`/
`applicationUpdate.*`）是**无条件注册**的——窗口内任何 JS 都能调
`system.openPath`（启动任意程序/URL）、写 `storage`、驱动更新器。

**本轮改动**（`src/fasthtml_desktop/application.py`）：
- 新增 `CORE_API_GROUPS = ("system", "window", "storage", "applicationUpdate")`；
- `Application(..., core_api=None)`：默认 `None` = 全量开放（**向后兼容，现有应用逐字节不变**）；
  传 `core_api=["storage"]` 只注册该组；`core_api=[]` 关掉全部核心 API，只剩业务
  `@api_method`（锁定姿态）；
- 构造期校验未知组名（fail fast），拒绝把单个字符串当一组迭代。

**判据**：`tests/test_core_api_capability.py` 11 条。
**差距变化**：`gap_open 1 → 0`。

### 0.2.40（2026-12-11）— 关闭 G08：进度节流
（详见 CHANGELOG.md；本轮还发现首版漏发 100% 终态，由判据抓出并补齐。）

## 4. 下一轮计划（候选，按 Tauri 差距价值排序）

1. **CSP 注入**：Tauri 默认对加载页面施加内容安全策略；本框架的 FastHTML 页面
   尚无 CSP 头。对标项：`server.py` 加可配置 CSP。
2. **能力文件化**：把 0.2.41 的 `core_api` 参数提升为 `forge.toml` 的
   `[capabilities]` 表（与 G05 的未知键校验串联，拼错即拒绝）。
3. **系统托盘**：Tauri 的 `tray-icon`；本框架最小形态（托盘图标 + 退出项）。

（~~4. 窗口状态持久化~~ —— 0.2.42 已收口为 G17/G18。）

## 5. 已知定位差异（不是缺陷，需产品决策）

| Tauri 有 | 本框架现状 | 性质 |
|---|---|---|
| Rust 原生插件（objc2/windows-crate 直调） | Python ctypes/ctypes 桥 | 语言栈差异 |
| 单一自足二进制（3–10 MB） | PyInstaller 目录 + Python 运行时 | 分发形态差异 |
| 官方插件市场（~80 插件） | 无插件市场（能力经 `core_api`/业务 API 扩展） | 生态差异 |
| Deno/Node 单测前端 runner | pytest（已有 639 判据） | 测试栈差异 |
| 内置自动更新（ed25519 签名） | `ApplicationUpdater`（GitHub releases + SHA-256） | 均已实现，签名机制不同 |

## 6. 维护纪律（每一轮必须）

1. 代码改动落地 → 全量 `pytest` 绿；
2. 更新 §2 登记表（状态/轮次/判据三列必须同时填）；
3. 在 §3 追加本轮记录：对标发现 → 改动 → 判据 → **差距变化（X → Y）**；
4. 更新 `README.md` 的对标小节与命令表；
5. `git commit` + push，提交信息里带轮次号与差距号（例：`0.2.41: G01 能力门控`）。