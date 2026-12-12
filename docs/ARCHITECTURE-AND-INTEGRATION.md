# Architecture Review & Integration Test Report

> **历史快照**（0.2.x 早期复盘）：文中行数/文件数/用例数均为当时实测值，
> 保留其审查方法与当时结论的原始记录。现行架构以
> [ARCHITECTURE-MAPPING.md](ARCHITECTURE-MAPPING.md) 与唯一活文档
> [TAURI-BENCHMARK.md](TAURI-BENCHMARK.md) 为准（`Application` 此后经历
> G05 五步拆分：server/lifecycle/runners/window_state/capabilities 等）。

## 1. 架构合理性审查（高内聚 / 低耦合 / 分层次 / 模块化）

### 审查方法（实证，不靠印象）
- AST 解析全部 38 个源文件，构建内部依赖图，DFS 检测循环依赖，统计出度。
- 逐文件读源码，识别跨模块私有访问、上帝类、职责混杂。

### 审查前发现
| 问题 | 证据 | 性质 |
|---|---|---|
| 循环依赖 | DFS 检测 = NONE | ✅ 合理，无需改 |
| 模块化 | bridge/desktop/mcp/mcp_tools/pkg/services/storage/ui/update/commands 九个子包，边界清晰 | ✅ 合理 |
| 启动耦合 | 顶层 `__init__.py` 用 PEP 562 惰性导入，`import fasthtml_desktop` 不加载 UI/MCP/webview | ✅ 合理 |
| `Application` 上帝类 | 出度 10、231 行；内联 FastHTML+FastAPI 构建、uvicorn 启动、health/version、窗口编排 | ⚠️ 低内聚 |
| 跨模块私有访问 | `application.py` 直接读 `bridge._methods` | ⚠️ 高耦合 |
| 头注释畸形 | 5 个文件 `Source: ..."""` + `# """...` | ⚠️ 残留 |

### 优化（克制，公开 API 零改动，全部 TDD 锁定）
1. **抽出 `server.py` 服务层**：把 ASGI 构建（FastHTML UI + mounted FastAPI `/api`）、uvicorn 后台启动/就绪探测、headless serve 从 `Application` 外聚。`Application.build_asgi()/_start_server()/serve()` 保留原签名，只委托。HTTP 关注点集中，`Application` 回归编排/生命周期职责。
2. **`Bridge.methods` 公开只读视图**（`MappingProxyType`）：`mcp_server()` 用它，消除跨模块私有访问；`_methods` 保留向后兼容。
3. **清理 5 个畸形头注释**：合并为单一合法 docstring。

### 优化后核验
- 循环依赖仍 = NONE；`Application` 不再内联任何 FastAPI/uvicorn 代码（架构测试断言）。
- 新增 `tests/test_server_layer.py`（7 项）锁定分层契约；全量 254 项无回归。
- **诚实说明**：出度数字 10→10 未变（server 替换了 ui 的位置），改进的是职责内聚而非依赖计数——不靠数字游戏。

## 2. 联调测试（真实跨模块协作，不 mock 核心）

用 `tests/test_integration.py`（6 项）走 scaffolded app 的真实路径：

1. `forge new` 生成项目 → `Settings.load` → `create_application`（真实 import 业务模块）
2. Bridge RPC：业务 `@api_method` + system + storage + 稳定错误码
3. 真实 ASGI：FastHTML 根 UI + mounted FastAPI `/api`（health / version / openapi / docs）
4. FastMCP：业务方法 → MCP 工具 + 角色过滤（deployer/auditor/implementor）
5. 事件发射 → WebView 注入 JS（`__forgeDispatch`）
6. 真实 uvicorn 后台线程 → TCP socket 健康端点

### 联调抓到并修复的真实 bug
- **scaffold 业务方法注册不上（高危）**：模板 `api/api.py` 用 `class Api:` 包裹 `@api_method`，但 `create_application` 把导入的**模块**传给 `Bridge.register_api()`，后者只扫描模块**一级** callable 的 `__forge_api_method__`——类包裹的方法扫不到，`ValueError: 业务 API 没有使用 @api_method 注册任何方法`。核查 PPX 上游 runtime 同样是 `register_api(module)`，证明其模板必为模块级函数。已把模板改为模块级 `@api_method def greet(...)`（贴合上游，不自造），并删掉 `src/app.py` 里从未被注册的 `class Api` 死代码。
- **旧测试锁定错误结构（中危）**：`test_new_e2e.py` 断言生成模块有 `Api` 类——模板改正后该断言失效，已改为断言模块级 `greet` 函数 + `@forge_api_method` 标记，并清理模块缓存防串扰。

两种测试顺序（integration→scaffold→e2e→new 及反向）均通过，证明无模块缓存串扰。

## 3. 结论
架构符合高内聚、低耦合、分层、模块化：无循环依赖、九子包边界清晰、惰性导入降启动耦合、HTTP 服务层已独立。联调覆盖 scaffold→RPC→ASGI→MCP→事件→真实 socket 全链路，抓出并修复 2 个单点测试漏掉的真实集成 bug。全量测试以 `python -m pytest -q` 实跑为准（用例数随迭代变化，不写死数字）。
