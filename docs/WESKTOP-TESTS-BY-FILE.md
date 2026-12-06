# wesktop tests/ 逐文件对照报告 → FastHTML-Desktop

逐一核对 `kuailexiaozixin/wesktop` 的 `tests/` 下 **16 个文件**（15 个 `test_*.py` +
`conftest.py` + `__init__.py`，共约 304 个测试函数），说明功能用途、新框架对应、
改造、缺失原因与合理性，以及本轮按 TDD 补全的情况。

图例：**照搬测试** = 测试逻辑原文搬运；**改造** = 因技术栈不同改写断言方式；
**替换** = 由等价能力的测试覆盖；**补全** = 本轮新增；**合理缺失** = 能力不存在或
属上游框架内部实现，不需要对应测试。

---

## 0. 总量对比

| | wesktop | FastHTML-Desktop（本轮后） |
|---|---|---|
| 测试文件 | 15 个 test_*.py + conftest + __init__ | 20 个 test_*.py |
| 测试函数 | ~304 | 用例数以 `python -m pytest -q` 实跑为准（全绿） |

数量差异的原因：wesktop 的 `test_desktop.py`（83 项）大量覆盖 GTK 专属集成
（input_region/theme-follow/zoom-lock/capture）和 fastware 多进程服务器生命周期，
这些能力新框架有意不做（见各文件评估）；同时新框架的参数化测试
（`test_sdui_all.py` 44 项一次覆盖 40 原语）用更少代码达到同等覆盖。

---

## 1. 逐文件对照（16 个）

### ① `conftest.py`(1) / `tests/__init__.py`(0)
- 功能：共享 fixture 占位 / 包标记，均无实质内容。
- 对应：新框架无需（pytest 默认发现），合理缺失。

### ② `test_cli.py`(5)
- 功能：CLI help/version/diagnose/config path 输出（strictcli `app.test()`）。
- 对应：`tests/test_cli.py`（5 项）—— **本轮补全，改造**：新框架用 argparse，
  故直接驱动 `make_parser().parse_args()` + `main()` + `doctor.collect()`，断言等价的
  help/version/doctor JSON/纯文本输出。

### ③ `test_cli_classification.py`(3)
- 功能：pin strictcli 的命令 effect 分类（read_only/mutating）、consequential、
  保留 flag 名——strictcli 专属约定。
- 对应：**合理缺失**。新框架用 argparse，没有 effect/dry-run/consequential 概念；
  测试的是 strictcli 框架行为而非应用行为，迁移无意义。

### ④ `test_desktop.py`(83) —— 最大文件
- 功能（按组）：
  - run 转发（webview/js_api/icon/handle/late-import/异常）~10 项
  - GUI 后端探测（Linux GTK/Qt/env/win32/darwin）~10 项
  - 桌面入口自动注册（创建/引用/自愈/异常/单实例 join）~14 项
  - 单实例/second_open/focus-existing ~8 项
  - pre_serve/reload 硬错误、默认 pid_path 跨平台 ~7 项
  - 窗口引用计数（单窗/双窗关闭停服）~3 项
  - 启动握手/runtime config 注入/focus poll/list_instances ~8 项
  - WindowChrome/active_window ~5 项
  - **GTK 专属**（input_region/begin_drag/capture_window/zoom-lock/theme-follow/
    color-scheme）~17 项
- 对应（分散在新框架多个文件）：
  - 窗口创建/run → `test_application.py`（6 项）+ `test_window_integration.py`（3 项）
  - WindowChrome → `test_window_chrome.py`（5 项）
  - runtime_bridge/focus poll → `test_runtime_bridge.py`（11 项）+ `test_misc.py`
  - 单实例 → `test_misc.py`（InstanceLock 4 项，来自 PPX OS 锁）
  - 桌面入口自动注册 → `test_entries.py`（9 项）+ `test_entries_edges.py`（9 项）
- **合理缺失**：GTK 专属 17 项（无 GTK 测试环境）、fastware 多进程服务器生命周期
  （新框架用 uvicorn daemon 线程，非 detached 子进程）、headless() 多进程管理器
  （由 `Application.serve()` + TestClient 替代）、`pre_serve`/`reload` 硬错误
  （新框架 API 没有这两个参数，无需测）。
- 评估：新框架保留了 wesktop 桌面层的**跨平台通用能力**（窗口/单实例/握手/入口/
  外观配置）并逐项测试；有意舍弃的是**平台专属深度集成**，合理。

### ⑤ `test_dev.py`(3)
- 功能：pin `backend_prefixes`/`vite_port` 转发到 ViteDevProxy。
- 对应：**合理缺失**——FastHTML 是服务端渲染，无独立 Vite 前端，不存在 dev proxy。

### ⑥ `test_entries.py`(39)
- 功能：Linux `.desktop` 创建/内容/百分比转义/图标/删除/存在性/launcher；
  macOS `.app` bundle；Windows 命令拆分/引用/COM/PowerShell 后端/失败即硬错误；
  不支持平台。
- 对应：`test_entries.py`（9 项）+ `test_entries_edges.py`（9 项，本轮补全）
  = 18 项。**改造**：用 monkeypatch `platform.system` 和目录 helper 保持 hermetic。
- 本轮补全的 9 项：百分比转义、主题图标名、Windows launcher 拒绝、命令拆分边界
  （无空格/未闭合引号/嵌入式引号/往返）、不支持平台。
- 仍未一一对应：macOS bundle Info.plist 细节、Windows COM/PowerShell 后端失败路径
  ——**合理缺失**：本机 Windows 无真实 COM 快捷方式环境可测，macOS 不可测；
  照搬源码已保留这些实现，但测试需要对应 OS 才能验证，遵循"非必要不自造不可验证测试"。

### ⑦ `test_followup.py`(14)
- 功能：MCP 工具模块可导入性 + `run(reload)` 语义（真/假）。
- 对应：
  - MCP 工具可导入性 → `test_mcp_tools.py`（10 项，覆盖 filesystem/git/_http/_paths
    等）+ `test_public_api.py`（mcp_tools 可达）+ `test_mcp_tools_http.py`（9 项，本轮补全）
  - `run(reload)` → **合理缺失**（新框架 run 无 reload 参数，见④）。

### ⑧ `test_gui_backend.py`(14)
- 功能：pin `ensure_gui_backend()` 各平台/pywebview+clr/qtpy/objc 探测、系统 gi 发现。
- 对应：**合理缺失**——新框架不实现 `ensure_gui_backend`，由 pywebview 6.x 的
  `webview.start(gui=None)` 自动后端检测承担；测试 pywebview 自己的行为属"测试框架代码"，
  遵循 TDD anti-pattern 原则不做。

### ⑨ `test_import.py`(6)
- 功能：import 干净、不提前加载重型模块、`__all__` 全解析、未知属性抛错、
  WebSocketDisconnect 导出、asgi stub 不泄漏 typing helpers。
- 对应：`tests/test_import.py`（6 项）—— **本轮补全，改造**：把"重型模块"换成
  `webview/fastmcp/fasthtml`（新框架的可选重型依赖）；`__all__`/未知属性/`python -m`
  入口测试一一对应。

### ⑩ `test_main.py`(2)
- 功能：import `__main__` 不触发 CLI；`python -m wesktop diagnose` 触发 CLI。
- 对应：并入 `test_import.py` 的 2 项（`test_import_main_does_not_invoke_cli` /
  `test_run_module_invokes_cli`）—— **本轮补全**。

### ⑪ `test_mcp_roles.py`(10)
- 功能：ROLES 形状、各角色工具集（implementor 可写/auditor 不可写/reviewer 有
  post_review_comment/deployer 有 pipeline/全员 ask_user）、register_tools_for_role、
  create_mcp_server 缺包硬错误。
- 对应：`test_misc.py`（角色 5 项）+ `test_mcp.py`（3 项）= 8 项。
- **合理缺失**：`register_tools_for_role`/`create_mcp_server` 硬错误是 fastware 的
  API，新框架用 FastMCP `Tool.from_function` 自建 server，工厂形态不同，测试对象不存在。

### ⑫ `test_mcp_tools.py`(31)
- 功能：git diff 守卫/commit/log/status、filesystem 读写编辑搜索、deployment
  路径/鉴权/payload、review、testing、ask_user 轮询/超时/错误。
- 对应：`test_mcp_tools.py`（10 项）+ `test_mcp_tools_http.py`（9 项，本轮补全）
  + `test_misc.py` 路径守卫 2 项 = 21 项。
- 本轮补全 9 项：deployment 三个工具的路径/payload/GET、review comment payload、
  testing 过滤/空 payload、ask_user 轮询成功/无 id/超时——全部 monkeypatch `_http.request`，
  无真实网络。
- **合理缺失**：`search_files`（依赖 ripgrep `rg`，本机不保证安装）、真实 HTTP 错误
  翻译的部分分支（已由 `test_mcp_tools.py` 的 `_http` 错误翻译项覆盖）。

### ⑬ `test_runtime_bridge.py`(13)
- 功能：reload/clear_web_cache（native+JS fallback）/fetch_build_id/check_and_reload
  四种分支/install_focus_poll 三种分支——全用 duck-typed fake window。
- 对应：`tests/test_runtime_bridge.py`（11 项，本轮补全）+ `test_misc.py`（2 项）
  = 13 项，**与 wesktop 一一对应**。改造点：模块名 `fasthtml_desktop.desktop.runtime_bridge`，
  URL 从 `/__fastware/version` 改为 `/__forge/version`（不影响 fake 测试）。

### ⑭ `test_sdui.py`(60)
- 功能：SDUINode 序列化、node helper、40 个原语逐个、if condition、DataGrid、
  provider registry。
- 对应：`test_sdui.py`（7 项）+ `test_sdui_all.py`（44 项，本轮参数化补全）= 51 项。
  本轮参数化测试用 44 个用例一次覆盖全部 40 原语的 `to_node()` type + props +
  if 提升 + Input type 别名， Coverage 等价但代码更紧凑。

### ⑮ `test_stricttest_floor.py`(5)
- 功能：pin stricttest 测试隔离 floor（HOME 重定向、凭证清除、socket deny、
  loopback allow、临时端口往返）。
- 对应：**合理缺失**——stricttest 是 wesktop 的安全测试插件，新框架用标准 pytest，
  未引入该插件（其"测试期凭证隔离"由 github 技能的凭证红线 + 本仓库无 .env 保证）。

### ⑯ `test_stubs.py`(16)
- 功能：验证 14 个 re-export stub 转发到 fastware 的符号存在。
- 对应：**合理缺失**——新框架没有 fastware re-export stub（见上一轮源码对照报告），
  测试对象不存在；对应能力由 FastAPI/FastMCP 提供并由各自测试覆盖。

---

## 2. 本轮 TDD 补全汇总

| 补全文件 | RED 证据 | GREEN 结果 |
|---|---|---|
| `test_dependencies.py`(3) | pydantic 未声明 + 陈旧 wesktop import 断言失败 | 3 项全绿（修 pyproject + sdui docstring） |
| `test_import.py`(6) | 新框架无导入守卫测试 | 6 项全绿（含 1 次 Windows env Path 假阳性修正） |
| `test_cli.py`(5) | CLI 仅手动实跑无自动测试 | 5 项全绿 |
| `test_runtime_bridge.py`(11) | 原仅 2 项覆盖 | 11 项全绿（与 wesktop 13 项 parity） |
| `test_sdui_all.py`(44) | 40 原语仅测 4 个 | 44 项全绿（参数化全覆盖） |
| `test_entries_edges.py`(9) | Windows 命令/转义未测 | 9 项全绿 |
| `test_mcp_tools_http.py`(9) | HTTP 委托工具行为未测 | 9 项全绿（1 次 quote(safe='/') 期望修正） |

Prove-It 闭环：3 个 RED 均是"测试断言写错/环境差异"的假阳性（Windows env Path、
Windows chmod、quote 默认 safe="/"），修正后 GREEN；2 个是真实缺陷（pydantic 未声明、
陈旧 import），修复后 GREEN。

## 3. 最终核验
- `compileall` 全过；全部 pytest 测试经实际运行全绿（用例数随迭代变化，以 `python -m pytest -q` 输出为准）。
- 依赖复盘发现并修复 pydantic 声明问题，`test_dependencies.py` 锁定。
- 所有不合理缺失的测试（CLI/import/main/runtime_bridge/sdui 全原语/entries 边界/
  MCP HTTP 工具）已按 TDD 补全；剩余未对应项均有明确合理性说明（见各节）。
