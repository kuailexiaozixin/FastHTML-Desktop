# wesktop 根文件逐文件对照报告（除 src/ 与 tests/）

逐一核对 `kuailexiaozixin/wesktop` 仓库根目录下、除 `src/` 与 `tests/` 之外的
每个文件/目录的功能用途、在 FastHTML-Desktop 中的对应、改造，以及缺失原因与
合理性；不合理缺失的已补全。

图例：**对应** = 新框架有等价文件；**改造** = 搬运/改写后适配；**合理缺失** =
上游专有工具链/工作流，无需对应；**补全** = 本轮新增。

---

## A. 项目文档（4 个）

**① `README.md`(149)** — 项目定义、快速上手、CLI 表、架构、与 Electron 对比、模块布局、依赖、文档链接。
- 对应：`README.md`（本框架）—— **改造**：保留"定位/快速上手/技术栈对比/架构映射/许可"结构，换成 FastHTML-Desktop 的技术栈与仓库链接；新增 PROVENANCE/架构映射文档入口。

**② `LICENSE`(21)** — MIT 原文（Copyright smm-h）。
- 对应：`LICENSE`（AGPL-3.0 全文）—— **改造**：本框架由于照搬 PPX（AGPL）代码，采用单一 AGPL-3.0（见 PROVENANCE.md 的许可证矩阵）；wesktop 的 MIT 署名在搬运的源码文件头保留。

**③ `CHANGELOG.md`(421)** — rlsbl 自动生成的变更日志（0.12.x 等）。
- 对应：**合理缺失（本轮未建）**——新框架处于 0.1.0 初始版本，尚无历史变更。属"内容尚不存在"，非能力缺失。可后续按 release 建立。

**④ `CLAUDE.md`(202)** — selfdoc 从 `.stricttools/docs/_CLAUDE.md` 自动生成的 AI 协作指南（架构、约定、开发命令）。
- 对应：**合理缺失**——它绑定 wesktop 的 selfdoc/stricttools 工具链和 fastware 架构，描述的是上游内部协作方式；新框架的协作信息已在 README + docs/ 三份报告覆盖，搬运会指向不存在的工具链。

## B. Python 构建/锁定（2 个）

**⑤ `pyproject.toml`(77)** — Python 包元数据：hatchling 构建、依赖（fastware[all]/pywebview/strictcli/pydantic）、CLI 入口、dependency-groups、pytest 配置（含 stricttest floor）。
- 对应：`pyproject.toml`—— **改造**：setuptools 构建、依赖改为 FastAPI/uvicorn/pywebview/packaging/pydantic + extras（python-fasthtml/fastmcp/pyinstaller/pytest/httpx）、CLI 入口 `forge = fasthtml_desktop.cli:main`、AGPL 许可、sparse sdist。

**⑥ `uv.lock`(1378)** — uv 生成的精确依赖锁。
- 对应：**合理缺失**——新框架未用 uv 管理（本机用 D:/Python + pip 实证），且本轮已核实所有依赖的本机版本（见 DEPENDENCY-REVIEW.md）。锁文件需 `uv lock` 生成，属可选工程化资产，非能力缺失。

## C. npm shim（3 个）—— 合理缺失

**⑦ `package.json`(34)** / **⑧ `package-lock.json`(19)** / **⑨ `bin/cli.js`(16)** — npm 包：把 `wesktop` 命令作为 `npx wesktop` shim 提供，`cli.js` 检查 python3 后 `spawnSync("python3", ["-m","wesktop", ...])`。
- 对应：**合理缺失**——这是 wesktop 为"npx 一键诊断"提供的 npm 分发渠道。新框架是全新项目，CLI 通过 pip 的 console_scripts（`forge` 命令）提供，功能等价；除非要支持 npx 分发，否则无需 npm shim。属分发渠道选择，非能力缺失。

## D. CI / 发布工作流（3 个）

**⑩ `.github/workflows/ci.yml`(22)** — push/PR 触发，ubuntu + Python 3.12/3.13/3.14，`uv sync` + import 检查。
- 对应：`.github/workflows/ci.yml`—— **改造**：Python 3.10/3.11/3.12/3.13 × ubuntu/windows，`pip install -e ".[dev,mcp]"` + `compileall` + `pytest`（比上游多跑测试门禁）。

**⑪ `.github/workflows/ci-pypi.yml`(34)** — 锁文件 + ripgrep + gitleaks 的强化 CI。
- 对应：**合理缺失**——新框架无 uv.lock、MCP 工具不依赖 ripgrep 做 CI 门禁；gitleaks 密钥扫描属安全增强，可用 GitHub 内置 secret scanning 替代。工程化差异，非能力缺失。

**⑫ `.github/workflows/publish.yml`(245)** — rlsbl 发布流水线：CI gate（等 CI 成功）、PyPI/npm 双目标、OIDC trusted publishing、并发控制。
- 对应：**合理缺失**——新框架 0.1.0 尚未发布到 PyPI，无发布流水线需求；upstream 的 rlsbl 工具链本框架未引入。属"发布阶段资产"，非能力缺失。

## E. 忽略规则（2 个）

**⑬ `.gitignore`(28)** — Python/npm 产物、`.env`、`.credentials.json`、rlsbl 临时文件。
- 对应：`.gitignore`—— **改造**：保留 Python 产物/venv/.pytest_cache/.env 忽略，新增 `*.token`/`*_token.txt`（防密钥入库，符合用户红线）。

**⑭ `.npmignore`(34)** — npm 包排除 tests/docs/todo/.rlsbl/*.py/*.toml 等。
- 对应：**合理缺失**——无 npm 包，见 C 节。

## F. 工具链配置（6 个）—— 多数合理缺失

**⑮ `selfdoc.json`(54)** — selfdoc 文档生成配置（source/docs/output/search_engine/author/versions/assembly）。
- 对应：**合理缺失**——selfdoc 是上游的文档站点生成器，新框架用普通 Markdown 文档，不引入该工具链。

**⑯ `.strictcli/schema.json`(201)** — strictcli 的 CLI schema（命令/flag 结构校验）。
- 对应：**合理缺失**——新框架用 argparse 而非 strictcli，无 schema 需求。

**⑰ `.rlsbl/config.json`(25)** / **⑱ `.rlsbl/managed-files.json`(13)** / **⑲ `.rlsbl/version`(1)** — rlsbl 发布工具的 targets（pypi/npm）、pubish_mode=ci、受管文件 SHA256、工具版本 0.121.5。
- 对应：**合理缺失**——rlsbl 是上游发布工具，本框架未引入（见 D 节 publish）。

**⑳ `.claude/settings.json`(3)** — Claude Code 的 hook 配置（此处为空 `{}`）。
- 对应：**合理缺失**——空配置，无实质内容。

**㉑ `.stricttools/.gitignore`(4)** — selfdoc 工具目录的忽略规则。
- 对应：**合理缺失**——同 selfdoc，工具链不存在。

## G. 辅助脚本（1 个）

**㉒ `scripts/probe_zoom_lock.py`(102)** — 手动探针：开真实窗口、缩放 WebKit 视图、验证 zoom lock 保持 1:1；需要 display + GTK，属人工验证脚本。
- 对应：**合理缺失**——zoom lock 是 wesktop 的 GTK 专属深度集成，本框架未搬（见源码/测试对照报告的 GTK 专属说明）；探针依赖 GTK 环境，本机不可验证，遵循"非必要不自造"。

## H. 开发笔记（10 个）

**㉓ `todo/*.md`(9 个) + `todo/crawl_debug.py`(580)** — 上游开发待办与技术笔记（app-update-cache、daemon-thread-serve、platform-primitives、headless-crawl-diagnose、platform-vision、route-metadata、streamresponse-disconnect、granian-spawn-mode 等）+ 一个爬虫调试脚本。
- 对应：**合理缺失**——这是上游团队的内部研发过程记录，不是框架功能代码；新框架的路线图/已知改进项分散在 DEPENDENCY-REVIEW.md（如 tomli 声明）等文档中，无需搬运上游 todo。

---

## 本轮补全/修改汇总

| 项 | 动作 |
|---|---|
| README/LICENSE/pyproject/.gitignore/ci.yml | 改造落地（框架文档、AGPL、依赖声明、密钥红线、CI 门禁） |
| DEPENDENCY-REVIEW.md | 勘误：fasthtml 实为已安装（python-fasthtml 0.15.2），修 extras/doctor |
| FastHTML 核心地位 | 本轮新发现并修复：`build_asgi()` 用 FastHTML app 作根 UI + 挂载 FastAPI 子应用到 `/api`（共存，测试 `test_fasthtml_core.py` + `test_coexistence.py`） |

## 合理性结论
根目录 23 个文件/目录中，**5 个有对应（文档/构建/CI/忽略规则，均已改造落地）**，
其余 18 个是上游专有工具链（selfdoc/strictcli/rlsbl/npm shim/GTK 探针）或开发过程
记录（todo），属"能力不存在或内容尚不存在"的合理缺失——搬运它们只会引入对新框架
无意义的依赖和配置。所有**功能型**根文件（构建、CI、文档、忽略、许可）均已对应或改造。
