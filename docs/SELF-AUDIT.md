# Self-Audit Report — FastHTML-Desktop v0.1.0

严苛自我审查记录：对照原始需求逐条核对，主动挖掘漏洞（不自我认同），
发现即修复、修复即 TDD 锁定、全程实证。

## 审查方法
- 逐条对照原始需求 10 项。
- 全源码逐文件扫空壳/占位/未接线/陈旧引用。
- 测试有效性审计：无 skip/xfail，逐文件单独跑排顺序依赖。
- 文档真实性审计：命令/版本/URL/协议/署名 vs 实际。
- 端到端审计：`pip install -e .` → `forge --version` → `forge new` →
  `Settings.load(生成的 forge.toml)` → 生成 app 导入。

## 发现的漏洞与修复（均实证）

| # | 漏洞 | 严重度 | 修复 | TDD 锁定 |
|---|---|---|---|---|
| 1 | **`mcp_tools` 9 模块搬运后从未注册进 MCP server**——ROLES 白名单里的 read_file/git_status 等工具名无对应注册，是孤岛死代码 | 高 | `mcp/server.py` 新增 `_builtin_tools()` 收集 + 按 ROLES 过滤注册；business 方法与 built-in 共存 | `test_mcp_builtins.py`(4): deployer 见全部、auditor 仅只读、business+builtin 共存 |
| 2 | **`forge new` 生成的 forge.toml 缺 `[project]` 表头，Settings.load 直接失败**——`test_new.py` 只查文件存在/占位符替换，从不加载生成物，属测试假绿 | 高 | 模板加 `[project]` 表头 | `test_new_e2e.py`(3): 生成配置可加载、app 可导入、modules 可导入 |
| 3 | **模板 `@api_method("greet")` 无命名空间**，PPX 的 api_method 要求含点（user.greet），生成项目导入即 ValueError | 高 | 模板两处改为 `user.greet`，JS 调用同步 | 同上 `test_new_e2e.py` |
| 4 | **14 个 MIT 搬运文件无 MIT 许可全文声明**——MIT 要求随附版权+许可声明，AGPL 主仓库里缺 THIRD_PARTY_NOTICES 是合规瑕疵 | 中 | 新建 `THIRD_PARTY_NOTICES.md` 含 wesktop MIT 全文 + PPX AGPL 说明 | `test_license_notices.py`(3) |
| 5 | **PROVENANCE.md 来源表漏 4 类后续补全的 vendored 源码**（mcp_tools/entries/window_chrome/sdui），且含 2 个幽灵路径（single_instance.py 不存在、app.py 应为 application.py） | 中 | 补全 4 类来源、删幽灵路径、修文件名 | 脚本实证 18 个引用路径全部存在 |
| 6 | **文档硬写易变测试总数**（92 项 / 215 项 / 236 项），每轮必过时；我此前汇报的 236 也是未看真实计数的推测 | 中 | 改为"以 `python -m pytest -q` 实跑为准"，不写死数字 | 本次审核以实际 `pytest` 输出为准 |
| 7 | **文档对 FastHTML/FastAPI 关系描述滞后**（ARCHITECTURE-MAPPING 仍说 sdui not carried、FastAPI provides routes；ROOT-FILES 说默认 FastHTML app 忽略 FastAPI 挂载） | 中 | 更新为"FastHTML 根 UI + mounted FastAPI /api 共存；sdui 已补全" | 文档 grep 实证 |
| 8 | **工作区残留早期研究克隆**（_research/wesktop 浅克隆 + PPX.zip），虽不在交付仓库内，但违背"非必要不克隆/不下载" | 低 | 清理 _research 残留（交付仓库无依赖，已 grep 确认） | 清理后仓库 1.5M、无内嵌克隆/大文件 |

## 审查确认为"合理"的项（不构成漏洞）
- 37 个源文件中 22 vendored + 5 adapted + 2 composed + 8 极小 self-written（入口/胶水）——"能照搬就照搬"达标。
- 13 个 fastware stub 由 FastHTML+FastAPI+stdlib 等价替代——实测等价物存在，功能无缺失。
- 无 skip/xfail；26 个测试文件逐个单独跑全绿，无顺序依赖。
- 版本号一致（pyproject 与 __init__ 均 0.1.0）；README 命令均可执行（pip install -e . 实测成功构建 wheel）。
- doctor 正确识别 fasthtml 0.15.2（发行名 python-fasthtml）。

## 仍未覆盖且合理的缺口（非漏洞，明确记录）
- GTK 专属深度集成（input_region/theme-follow/zoom-lock/capture_window）：无 GTK 环境验证，遵循"非必要不自造不可验证代码"。
- headless() 多进程管理器：由 Application.serve() + TestClient 覆盖测试用途。
- PyPI 发布 / GitHub release：v0.1.0 未发布，README 已如实标注（不写虚假 pip install）。

## 结论
原始需求的核心（照搬开源、不克隆、TDD、五技术栈共存、四项目架构汇报、
仓库维护）均已落实；本次审查发现的 8 个漏洞（3 高 / 4 中 / 1 低）已全部
修复并用测试/实证锁定。最终以 `python -m pytest -q` 全绿、compileall 全过、
端到端安装链路实测为准。
