# QA Sweep Report — 回归 / 冒烟 / 组合 / 端到端 + 技能对齐

本轮一次性完成四类测试并依据四个技能包（fasthtml-desktop / fastapi / fastmcp /
pywebview）优化框架，全程"故意找红"——优先挖缺陷，不把红解释成测试写错。

## 一、四类测试

| 类别 | 文件 | 目的 |
|---|---|---|
| 回归 | `tests/test_regression.py`（13 项） | pin 住历次审查/API/UI/功能轮修的每个 bug，防改回去；另含冷启动/乱序/多版本维度（见 `docs/REGRESSION-TEST-REPORT.md`） |
| 冒烟 | `tests/test_smoke.py`（4 项） | 快速核心路径门禁：import + CLI version + 三个 health 端点 + 一次 RPC roundtrip |
| 组合 | `tests/test_combination.py`（4 项） | 模块两两/三三接缝：Bridge+Storage+System、FastHTML+FastAPI+Bridge、Application→MCP、InstanceLock+Application |
| 端到端 | `tests/test_e2e.py`（2 项） | 完整用户旅程 A(runtime): forge new→settings→create_application→RPC→UI→MCP；B(packaging): icon→spec→installer |

## 二、"故意找红"挖出的真缺陷（全部 Prove-It 修复）

1. **打包漏 fasthtml 子模块**（fasthtml-desktop 技能明确要求 `--collect-submodules fasthtml`）：
   spec.py 从 PPX（Vue）照搬，hiddenimports 只有业务模块 → 打包后 FastHTML 动态子模块
   缺失、运行时 ModuleNotFoundError（朴素冒烟会假绿）。已注入 `collect_submodules('fasthtml')`；
   同时按 pywebview 技能**不手加 webview**（其自带 hook 收集 lib/js/后端）。`test_packaging_skill_rules.py`。

2. **SSR 项目打包 100% 失败**：spec.py 硬要求 `gui/dist`（PPX 的 Vue 产物）存在，
   但 FastHTML 是服务端渲染、`forge new` 根本不生成 gui/dist → 新项目 `forge build` 必抛
   FileNotFoundError。已改为前端产物可选、存在才打包。`test_ssr_packaging.py`。

3. **真实 `forge dev` 流程丢失框架能力**（本轮最深缺陷）：app.py 传入自己的 FastHTML app
   时，build_asgi 直接返回它，既没有 `/__forge/health`（启动握手超时、应用起不来），
   也没有 `/api` OpenAPI（README/API-GUIDE 承诺的核心卖点失效）。已把挂载逻辑统一为
   `_mount_framework_capabilities`（health 探针 + /api 子应用，幂等、保留 caller app 身份）。
   `test_caller_app_health.py` + `test_e2e.py`。

## 三、技能对齐的其它优化

- **fastmcp 技能**：改用官方 `Client(transport=mcp)` 内存直连测 MCP（初始化/list/call 走真实
  客户端协议），不再只直接调 `server.list_tools()`。`test_mcp_official_client.py`。
- **fasthtml-desktop 技能**：把脆弱的路由内省断言（`asgi.routes` path 集合）改为真实 HTTP
  请求断言——health/version 改成 mount 子应用后顶层 path 变了，功能没丢，是测试太脆弱（`test_application.py`）。

## 四、清理垃圾

- 删除：`build/`（pip install -e 遗留旧产物）、全部 `__pycache__` / `*.pyc` / `.pytest_cache`、
  `/tmp` 下本轮辅助脚本与临时项目。
- 保留：所有未提交的测试/文档/源码修复（本轮成果）。
- .gitignore 已覆盖上述缓存，清理后 git 状态只剩有效改动。

## 五、核验
compileall 全过；冷启动（清缓存后）全量 **325 项全绿**；CLI 正常；
文档无易变数字；工作区无缓存垃圾。

结论：四类测试 + 技能对齐共新增 12 个测试文件，通过"故意找红"挖出并修复 3 个真缺陷
（打包漏 fasthtml、SSR 打包阻断、caller app 丢失 health+/api），其中第 3 个会让
`forge dev` 真实启动失败——是历轮单测从未覆盖的缝隙。
