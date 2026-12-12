# Dependency Review — FastHTML-Desktop

复盘对象是 `pyproject.toml` 声明的依赖、本机实际安装版本、以及源码真实的
`import` 使用。本次复盘发现并修复了 2 个真实缺陷。

> 版本列为复盘时点本机实测值（快照）；**声明约束一列始终以
> `pyproject.toml` 为准**。0.2.60+ 新增三个插件 extras（见下表 0.2.102 补登）。

## 1. 声明的依赖（pyproject.toml）

### 运行时核心依赖（`dependencies`，pip install 即装）
| 库 | 声明约束 | 本机版本 | 用途 |
|---|---|---|---|
| fastapi | >=0.110 | 0.165.0 | ASGI 内核：`Application.build_asgi()` 的路由/OpenAPI；`__forge/health`/`version` |
| uvicorn | >=0.30 | 0.55.0 | 本地 HTTP 服务（daemon 线程，供 pywebview 窗口加载） |
| pywebview | >=6.2 | 6.2.1 | 系统 WebView 原生窗口 + 文件对话框 + js_api 桥 |
| packaging | >=23.0 | 26.0 | `settings.py` 的语义化版本号校验（Version/InvalidVersion） |
| **pydantic** | >=2.0 | 2.14.4 | **本次复盘补声明**：`sdui.py` 40 个原语的 BaseModel/Field |
| **python-fasthtml** | >=0.12 | 0.15.2 | **0.2.132 提为核心依赖**（此前在 ui extra）：框架命名所指的默认 UI 核心——`build_asgi_app` 的默认 app 即 FastHTML app（test_fasthtml_core 钉死）；import 名为 `fasthtml` |

### 可选依赖（extras）
| extra | 库 | 本机版本 | 用途 |
|---|---|---|---|
| ui | （空别名，0.2.132 起兼容保留） | — | python-fasthtml 已提为核心依赖；旧 `pip install …[ui]` 命令继续有效（no-op） |
| mcp | fastmcp>=2.0 | 4.0.8 | `mcp/server.py` 的 FastMCP server + Tool.from_function |
| signing | cryptography>=42.0 | 已装 | `plugins/signing_plugin.py` Ed25519（0.2.70） |
| shortcuts | pynput>=1.7 | 已装 | `plugins/shortcut_plugin.py` 全局热键（0.2.60） |
| tray | pystray>=0.19 | 已装 | `plugins/tray_plugin.py` 系统托盘（0.2.77） |
| all | 上述全部 + pyinstaller>=6.0 | pyinstaller 6.22.3 | `pkg/spec.py` 打包 + 全部插件 extras |
| dev | pytest>=8.0, httpx>=0.27 | pytest 9.1.1 / httpx 0.28.1 | 测试 |

> **勘误（用户指正）**：初版复盘写 fasthtml "未安装" 是错误的——当时用
> `importlib.metadata.version('fasthtml')` 按**导入名**查元数据，而 PyPI 发行名是
> `python-fasthtml`。实测 `python-fasthtml` 0.15.2 已装、`import fasthtml` 可用。
> 已修：pyproject 的 ui/all extras 改为 `python-fasthtml>=0.12`，doctor 按发行名查询、
> 按导入名报告，新增 `test_fasthtml_ui.py`(5) + `test_fasthtml_dependency_fix.py`(3)
> 用真实库验证 FastHTML UI 层（服务端渲染路由、bridge 脚本注入、端口探测）。

## 2. 传递依赖（未显式声明，由核心库带入）
- **starlette 1.10.0** — FastAPI 的底层 ASGI 工具（`fastapi.middleware`/responses 用到）。
- **pydantic 2.14.4** — 原本靠 FastAPI 传递引入；因 `sdui.py` **直接 import**，已提升为显式声明。

## 3. 条件/内建依赖（不需 pip 声明）
- `tomllib`（Python 3.11+ 标准库）/ `tomli`（3.10 fallback，`settings.py` 的 `try/except`）—— 注意：3.10 的 `tomli` 回退**未声明为依赖**，若在 3.10 且无 tomli 会失败。鉴于项目 `requires-python >=3.10`，建议后续把 `tomli; python_version<'3.11'` 加入依赖（本次记录为已知改进项，未强制，因为本机 3.13 用 tomllib）。
- `msvcrt`（Windows）/ `fcntl`（POSIX）—— stdlib，`instance.py` 单实例锁按平台分支。
- `win32com.client` —— `entries.py` Windows COM 快捷方式后端的可选依赖；无 pywin32 时自动回退 PowerShell（`find_spec` 探测），**不是必需依赖**。

## 4. 纯标准库（无外部依赖）
bridge、instance、storage、paths、entries、runtime_bridge、mcp_tools 全部只依赖
stdlib（json/urllib/pathlib/subprocess/threading 等）——这是照搬 wesktop/PPX 时
刻意保持的"零内部依赖、零重型外部依赖"设计。

## 5. 本次复盘发现并修复的 2 个真实缺陷（TDD 闭环）
1. **pydantic 未声明**：`sdui.py` 运行时 `from pydantic import BaseModel, Field`，但
   `pyproject.toml` 没有声明，仅靠 FastAPI 传递依赖可用——一旦换掉 FastAPI 或在精简
   环境安装就会 `ModuleNotFoundError`。RED 测试 `test_dependencies.py::test_pydantic_is_declared_runtime_dependency`
   失败 → GREEN：加入 `pydantic>=2.0`。
2. **陈旧的 wesktop import 示例**：`sdui.py` 模块 docstring 里残留 `from wesktop.sdui import ...`
   （照搬时未改），会误导读者以为依赖 wesktop 包。RED 测试 `test_no_stale_wesktop_import_in_runtime_code`
   失败 → GREEN：改为 `from fasthtml_desktop.sdui import ...`。测试同时豁免
   "vendored from wesktop" 这类合法署名注释。

新增 `tests/test_dependencies.py`（3 项）锁定以上修复，全量测试已纳入。
