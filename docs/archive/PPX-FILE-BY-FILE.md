# PPX 逐文件对照报告 → FastHTML-Desktop

逐一核对 `kuailexiaozixin/PPX` 的功能与每个文件，说明在 FastHTML-Desktop 中的
对应、改造、TDD 测试；无一一对应的给出缺失原因与合理性，不合理缺失的已按
TDD 补全。

图例：**照搬** = 源码原文搬运（保留 AGPL 署名）；**改造** = 搬运后适配；
**替换** = 由等价能力的库/实现提供；**补全** = 本审查轮新增；
**合理缺失** = 发布阶段资产/绑定上游工具链/不适用架构。

---

## 1. PPX 整体功能与用途 → 新框架对应

PPX 是一个"开发者只关心 Python 业务与 Web 界面，不管窗口协调/RPC/打包/框架升级"
的桌面框架，发布两个包：

- **ppx-py**（PyPI）：Python 运行时、RPC 服务端、窗口、存储、CLI、更新器、
  PyInstaller 与三端安装器。
- **ppx-js**（npm）：等待 pywebview Bridge、RPC 调用、事件、超时、错误、TS 类型。

调用链：Web → ppx-js（requestId/超时）→ pywebview `Bridge.call()` → ppx-py 白名单
查找 `@api_method` → 执行同步/异步业务 → 严格 JSON 校验后返回。

**整体对应：**

| PPX 整体能力 | FastHTML-Desktop 对应 | 类别 |
|---|---|---|
| ppx-py RPC 内核（桥/错误码/白名单/异步） | `bridge/__init__.py` | 照搬 |
| 应用生命周期 + 内置 system/window/storage RPC | `application.py` + `services/system.py` + `storage/` | 照搬+改造（FastAPI/FastHTML ASGI） |
| typed TOML 配置 + 路径守卫 | `settings.py` + `paths.py` | 照搬 |
| 单实例锁 | `instance.py` | 照搬 |
| CLI（new/init/dev/doctor/icon/build/update） | `cli.py` + `commands/{new,dev,doctor,build}.py`；icon 本轮补全；update 合理缺失 | 改造+补全 |
| 脚手架（三前端模板 + 图标资产） | `templates/basic/`（FastHTML SSR，无 Vite） | 替换 |
| PyInstaller spec + 三端安装器 | `pkg/spec.py` + `pkg/installer.py`（本轮补全） | 照搬+补全 |
| 框架自更新（SHA-256 清单/兼容契约/业务目录摘要保护） | 未搬（未发布 PyPI，无 release） | 合理缺失 |
| 成品应用自更新（检查/下载/校验/取消） | `update/application_update.py` + `application.py` 注册 RPC（本轮补全） | 照搬+补全 |
| ppx-js 浏览器桥（requestId/超时/PpxError/事件） | `ui/__init__.py` 注入脚本（本轮对齐 ppx-js 逻辑） | 替换+补全 |
| Vue 工作台 GUI（示例应用） | 无（FastHTML SSR 示例在 templates） | 替换 |
| tooling（tests/scripts/docs） | 本项目 tests/ + docs/ | 替换 |

---

## 2. 逐文件对照

### A. ppx-py 核心 `src/ppx_py/`（15 个文件）

| PPX 文件 | 功能 | 新框架对应 | 类别 | TDD |
|---|---|---|---|---|
| `__init__.py`(501B) | 公开 API 门面 + `__version__` | `fasthtml_desktop/__init__.py`（PEP562 惰性） | 改造 | test_import / test_public_api |
| `application.py`(5306B) | Application 生命周期、核心 API 注册、单实例、窗口 | `application.py` | 照搬+改造（ASGI 共存） | test_application / test_app_updater_wiring |
| `bridge.py`(5296B) | Bridge/JavascriptAPI/api_method/错误码/异步解析 | `bridge/__init__.py` | 照搬 | test_bridge（12 项） |
| `cli.py`(4005B) | argparse CLI | `cli.py` | 改造 | test_cli（5 项） |
| `instance.py`(1968B) | 跨平台单实例锁 | `instance.py` | 照搬 | test_misc（4 项） |
| `paths.py`(1282B) | resource_path/app_data_path + 穿越守卫 | `paths.py` | 照搬 | test_config_paths 等价项 |
| `project.py`(2106B) | find_project_root/load_settings/**read_lock/write_lock** | `project.py`（前两者） | 照搬（部分） | test_new_e2e |
| `settings.py`(14918B) | typed TOML 全量校验 | `settings.py`（349 行，字段基本齐全） | 照搬 | test_settings（10 项） |
| `scaffold.py`(10155B) | 三前端脚手架 + 图标复制 | `commands/new.py` + `templates/basic/` | 替换（简化) | test_new / test_new_e2e |
| `services/system.py`(4371B) | 内置 OS/窗口/对话框 RPC | `services/system.py` | 照搬 | test_application |
| `storage/json_store.py`(2504B) | 原子 JSON KV | `storage/json_store.py` | 照搬 | test_storage（8 项） |
| `runtime.py`(1019B) | create_application/run_project | `runtime.py` | 照搬 | test_application |
| `packaging/spec.py`(2888B) | PyInstaller spec 生成 | `pkg/spec.py` | 照搬 | 脚本实测生成 |
| `packaging/installer.py`(7911B) | 三端安装包生成+校验 | `pkg/installer.py`（**本轮补全**） | 照搬 | test_ppx_update_icon_installer（6 项） |
| `update/application_update.py`(10504B) | 成品应用检查/下载/校验/取消 | `update/application_update.py`（**本轮补全**） | 照搬 | 同上（5 项）+ test_app_updater_wiring（4 项） |

`project.py` 的 `read_lock/write_lock`：PPX 用 `ppx.lock` 锁定框架版本；本框架未发布、
无锁文件机制 → **合理缺失**（发布阶段资产）。

### B. commands/（6 个）

| 文件 | 功能 | 对应 | 类别 | TDD |
|---|---|---|---|---|
| `commands/__init__.py` | 命令导出 | 同名 | 照搬 | 导入 |
| `commands/build.py` | PyInstaller 构建 | `commands/build.py` | 照搬 | spec 实测 |
| `commands/dev.py` | Vite+运行时 | `commands/dev.py`（无 Vite，直接 serve） | 改造 | CLI 实跑 |
| `commands/doctor.py` | 项目+工具链检查 | `commands/doctor.py` | 改造 | test_cli |
| `commands/icon.py` | 三端图标生成 | `commands/icon.py`（**本轮补全**） | 照搬 | test_ppx_update_icon_installer（3 项） |
| `commands/update.py` | 框架自更新（SHA-256 清单/兼容契约/备份回滚） | 未搬 | **合理缺失** | — |

`commands/update.py` 判定理由：PPX 已发布 PyPI + GitHub Release，需要给"已安装用户"
安全升级框架；本框架 v0.1.0 **未发布 PyPI、无 release**（README 已如实标注），无更新源
可查，照搬只会引入对不存在清单的依赖。属发布阶段资产，合理缺失。

### C. ppx-js（浏览器桥，4 个核心文件）

| 文件 | 功能 | 对应 | 类别 | TDD |
|---|---|---|---|---|
| `src/index.js`(3863B) | PpxError/requestId/超时/ready/事件/on/dispatch | `ui/__init__.py` 注入脚本（**本轮对齐**） | 替换+补全 | test_bridge_js（5 项） |
| `src/index.d.ts`(674B) | TS 类型声明 | 无（Python 项目，无 TS 消费者） | 合理缺失 | — |
| `test/*` | JS 单测 | 无（注入脚本由 Python 侧 TestClient 测 HTML） | 替换 | test_fasthtml_ui |
| `package.json` | npm 包元数据 | 无（不作为 npm 包分发） | 合理缺失 | — |

### D. update/（框架更新，2 个）— 合理缺失

`update/__init__.py` + `update/application_update.py`（注意：PPX 的 `update/` 此处指
框架更新包，与 `commands/update.py` 配套）。本框架未发布、无更新源 → 合理缺失，
理由同 B。

### E. template/（图标资产）— 合理缺失

`template/assets/{logo.png,logo.ico,logo.icns,dmg-background.png}`：PPX 打包用的
示例图标。本框架 `commands/icon.py` 已具备从用户源图生成三端图标的能力（本轮补全），
不需要预置示例图标 → 合理缺失。

### F. 根目录文件（约 20 个）

- `README.md`(34KB)/`CHANGELOG.md`/`LICENSE`(AGPL) → 本框架 README/无 CHANGELOG（初始版本）/LICENSE(AGPL) 对应。
- `ppx.toml`/`ppx.lock`/`ppx-update.json` → `forge.toml`；lock/update 清单因未发布合理缺失。
- `package.json`/`pnpm-lock.yaml`/`pnpm-workspace.yaml` → 无 npm 前端，合理缺失。
- `grab.sh` + `p/`（大量 .bin/.sh）→ **PPX 的二进制运行时补丁/下载脚本**，与跨平台桌面框架核心无关，且含二进制 blob，明确不搬（合理缺失）。
- `gui/`（Vue 工作台：App.vue/main.js/vite.config/components/assets）→ FastHTML SSR 示例替代（templates/basic），合理替换。
- `.github/workflows/*` → 本框架 `.github/workflows/ci.yml`（TDD 门禁）；publish 因未发布合理缺失。
- `.vscode/*`/`.gitignore`/`mac.txt` → 编辑配置/忽略/平台备注，多数合理缺失或已由 .gitignore 覆盖。
- `api/`（示例业务）/`api/resources/` → templates/basic/api 对应。

---

## 3. 本审查轮补全汇总（TDD）

| 补全项 | RED | GREEN |
|---|---|---|
| `pkg/installer.py` 三端安装包 | ModuleNotFoundError | 6 项全绿 |
| `update/application_update.py` 成品更新 | ModuleNotFoundError | 5 项全绿 |
| `commands/icon.py` 图标生成 | ModuleNotFoundError | 3 项全绿 |
| Application 注册 applicationUpdate.* 4 RPC | AttributeError | 4 项全绿 |
| ppx-js 等价 bridge 脚本（requestId/超时/PpxError/事件） | 5 项断言失败 | 5 项全绿 |
| 模板 JS 语义对齐新 bridge | r.ok 断言失败 | 1 项全绿 |

Prove-It 修正：`bytes_to_size` 格式（保留 PPX 原版 `512.0 B`，改测试期望而非改照搬代码）。

## 4. 核验
- compileall 全过；`python -m pytest` 全绿（用例数以实跑为准）。
- 端到端：`pip install -e .` → `forge new` → Settings.load(生成配置) → app 导入，均实测通过。
- PROVENANCE/THIRD_PARTY_NOTICES 覆盖新增的 3 个 PPX 照搬文件。
