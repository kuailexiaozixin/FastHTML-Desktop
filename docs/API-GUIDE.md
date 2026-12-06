# API Guide — FastHTML-Desktop

本指南的每条契约都由 `tests/test_api_contract.py` + `tests/test_api_hardening.py`
用真实运行验证（不是转述文档）。框架尚未发布 PyPI，安装走源码 `pip install -e .`。

## 1. Python 公开 API（`import fasthtml_desktop`）

顶层用 PEP 562 惰性导入；`import` 本身不加载 UI/MCP/webview 等重型模块。
`__all__` 中每个名字都可解析，包含：

- 应用：`Application`、`create_application`、`run_project`、`Settings`、`SettingsError`
- RPC：`Bridge`、`BridgeError`、`api_method`、`JavascriptAPI`
- 基础设施：`InstanceLock`、`JsonStorage`、`SystemService`、`resource_path`、`app_data_path`
- MCP：`build_mcp_server`、`ROLES`
- UI：`create_ui`、`WindowChrome`、`create_entry`/`remove_entry`/`entry_exists`
- SDUI：`SDUINode`、`node`、`register_sdui_provider`/`get_sdui_provider`/`list_sdui_providers`

## 2. Bridge RPC API（核心边界）

`@api_method("namespace.name")` 标记函数（名称**必须含点**，否则 `ValueError`）。
`Bridge.register_api()` 接受三种形式：
- **模块级函数**（推荐，脚手架默认）：扫描模块顶层 callable 的标记。
- **类实例**：扫描绑定方法。
- **类对象**：自动实例化后扫描（已加固；此前注册未绑定方法导致调用必失败）。

若模块里的 `@api_method` 包在类中，报错会列出方法名并提示改为模块级函数或传实例
（已加固；此前提示不可操作）。

`Bridge.call(method, params=None, request_id=None)` 返回统一信封：

```json
{ "ok": true, "data": ..., "error": null, "requestId": "..." }
```

- params：`null` / 对象（作 kwargs）/ 数组（作位置参数）；其它类型 → `INVALID_PARAMS`。
- `request_id` 缺省自动生成；传入则原样回显。
- 异步 handler 自动解析（同步桥接）。
- 返回值必须 JSON 可序列化；`NaN`/`inf` → `INVALID_RESULT`。

稳定错误码（不泄漏 traceback）：

| code | 含义 |
|---|---|
| `METHOD_NOT_FOUND` | 未注册的 RPC（含空 method） |
| `INVALID_PARAMS` | 参数类型/绑定错误 |
| `INVALID_RESULT` | 返回值不可 JSON 序列化 |
| `INTERNAL_ERROR` | handler 抛异常（详情仅进 Python 日志） |

`Bridge.emit(event, data)` 向 WebView 发事件；JSON 序列化会把 U+2028/U+2029
转义，避免破坏内联 JS。浏览器侧用注入的 `window.__forgeDispatch` 监听。

`JavascriptAPI` 只暴露 `call()`——前端拿不到注册/发射等 Python 侧能力。

## 3. REST API（FastAPI 子应用，mount 在 `/api`）

FastHTML（根 UI）与 FastAPI（`/api`）共存，均为 Starlette 系。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查 `{status, app}` |
| GET | `/api/openapi.json` | OpenAPI 3.x，title = `<app> API` |
| GET | `/api/docs` / `/api/redoc` | 交互式文档 |
| GET | `/` | FastHTML 服务端渲染首页（脚手架注册） |
| GET | `/__forge/health` | 框架健康（就绪探测用） |
| GET | `/__forge/version` | `{build_id, framework}` |

未知 `/api/*` → 404；方法不匹配 → 405。`Application.build_asgi()` 幂等（缓存结果），
调用方可传自定义 ASGI app 覆盖默认（此时 FastHTML/FastAPI 默认栈不生效）。

## 4. FastMCP Tools API

`Application.mcp_server(role=None)` 或 `build_mcp_server(settings, methods, role=...)`
返回 FastMCP server。工具来自：业务 `@api_method`（RPC 名中点→下划线）+ 内置工具
（read_file/git_status/ask_user 等，照搬 wesktop）。角色白名单过滤：
`deployer`(everything) / `implementor` / `auditor`(只读) / `reviewer`；默认最小权限。
工具可用 `server.call_tool(name, args)` 真实调用（已验证返回值）。

## 5. CLI API（`forge`）

`forge new <name> [--directory]` / `forge dev` / `forge build [--console]` /
`forge doctor [--json]` / `forge icon <source> [--output]`。
无子命令 → exit 2；`--help` → exit 0。各 handler 返回 int 作为退出码。
