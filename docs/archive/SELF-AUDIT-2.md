# Self-Audit — Round 2 (post PPX file-by-file audit)

第二轮严苛自审。与 Round 1 不同，本轮专门审查**上一轮审查之后新写的代码**——
因为刚补完代码就最容易再犯"搬了没接线"的同类错误。不自我认同，先挖漏洞。

## 审查方法
1. 审新增代码的接线（build→installer、CLI→icon、bridge→模板）。
2. 审新增模块的未测路径（icon 成功生成、JS 语法、installer 文件头、build 控制流）。
3. 审原始需求交付完整性（四项目架构汇报是否齐全）。
4. 审文档真实性（来源审计、过时陈述）。
5. 审工作区残留（克隆/下载/敏感信息）。

## 本轮挖出的漏洞与修复

| # | 漏洞 | 严重度 | 修复 | TDD 锁定 |
|---|---|---|---|---|
| 1 | **`commands/build.py` 调用 create_installer 缺失**——上一轮补了 `pkg/installer.py`，但 build 流程只做 PyInstaller 就打印"构建完成"，三端安装包功能是死的（与 Round 1 的 mcp_tools 死代码同类） | 高 | 照搬 PPX build.py 控制流：PyInstaller 成功且非 console 模式才 create_installer + 校验 | `test_wiring_audit2.py` + `test_build_wiring.py`（6 项：调用/跳过/失败短路） |
| 2 | **`commands/icon.py` 无 CLI 入口**——搬了图标生成模块但 CLI 没有 `icon` 子命令，用户无法调用 | 高 | cli.py 注册 `icon` 子命令（source/--output），handler=icon.run | `test_wiring_audit2.py`（2 项）+ `forge icon --help` 实跑 |
| 3 | **ppx-js bridge 逻辑未对齐**——注入脚本从 PPX 搬逻辑后，tests 只查字符串包含，未验证 JS 语法有效性 | 中 | 提取注入脚本用 `node --check` 实跑验证语法 | `test_untested_paths.py`（node --check，通过） |
| 4 | **新增模块未测路径**：icon 成功生成（只测了失败）、installer 文件头校验、build 控制流 | 中 | 补真实 PIL 生成三端图标（1024×1024 校验）+ deb/Windows 头校验 + build 控制流 | `test_untested_paths.py`(4) + `test_build_wiring.py`(3) |
| 5 | **ARCHITECTURE-MAPPING 过时陈述**：仍写 "installer flow (MVP: build only)"、"wesktop 只借 runtime_bridge/roles"（实际补了 4 类）、"ui composed"（bridge 逻辑已照搬 ppx-js） | 中 | 更新 Electron/Tauri 对照表与 Summary 反映真实状态 | 文档 grep 实证 |
| 6 | **PROVENANCE 来源表漏 3 个具体文件**（doctor.py/project.py/runtime.py） | 低 | 补 3 行来源映射 | 署名文件 basename 逐一 grep |

## 审查确认的"合理"项
- 所有新增能力（installer/icon/updater/bridge）均已接线并有真实测试，不再是死代码。
- 13 个 fastware stub、GTK 专属集成、headless 多进程管理器、PyPI 发布——理由同 Round 1，仍合理。
- `forge icon` 端到端真跑生成三端图标成功；node --check 通过；build 控制流 3 分支全测。
- CLI 所有子命令（new/doctor/build/dev/icon）解析正常。

## 反复核验
- compileall 全过；`python -m pytest` 全绿（总数以实跑为准，不写死）；每个测试文件单独跑全绿（无顺序依赖）。
- 新增测试文件：test_wiring_audit2 / test_build_wiring / test_untested_paths。
- 工作区无内嵌克隆/下载残留；无凭证/密码入库；.git/.pytest_cache/__pycache__ 均在 .gitignore。

## 结论
Round 2 挖出的 6 个漏洞（2 高 / 3 中 / 1 低）全部修复并 TDD 锁定。特别地，
"搬了代码没接线"这一同类错误在 installer 与 icon 上再次出现并被本轮抓住——
证明"补完代码后立即审接线"是必要纪律。至此两轮自审累计修复 14 个漏洞，
所有功能型代码均有测试覆盖且端到端可用。
