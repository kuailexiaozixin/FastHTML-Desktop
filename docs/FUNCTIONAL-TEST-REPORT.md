# Functional Test Report — FastHTML-Desktop

功能测试验证"功能真的能干它宣称的活"，用真实进程 / 真实文件 / 真实 git 仓库 /
真实安全边界，区别于 API 契约测试与 UI 测试。测试文件：`tests/test_functional.py`（8 项）。
配合既有的 `test_storage.py`/`test_mcp_tools.py`/`test_entries.py`/`test_ppx_*` 等功能测试。

## 本轮新增功能验证

### 1. 单实例锁：真正的跨进程互斥
- 进程 1 持有锁 → 进程 2（独立 Python 进程）必须被 `InstanceAlreadyRunning` 拒绝。
- 持锁进程退出后，进程 3 能重新获得锁。
- 旧 `test_misc.py` 只在同进程内 acquire/release/with，无法证明跨进程互斥——本测试补上核心功能。

### 2. 搜索功能（ripgrep 委托）
- `search_files()` 在真实文件里搜到内容，返回相对 worktree 的路径 + 行号（不泄漏绝对路径）。
- 无匹配时返回 `No matches found.`。`rg` 不在 PATH 时 skip（不假失败）。
- 注：`pattern` 是 ripgrep 正则，不是 glob（`*.txt` 是非法正则，用 `\.txt$`）。

### 3. 安全边界（路径穿越）
- `write_file(worktree, "../outside.txt")` 被拒，**且 worktree 外文件不被修改**——不只是报错，安全边界真的守住。
- `read_file` 对 `../` 与绝对路径逃逸均抛 `ValueError`，不泄漏外部文件内容。

### 4. git 工具（真实仓库）
- 真实 `git init`/`config`/`add` 后，`git_status` 显示新增文件、`git_commit` 成功、`git_log` 含提交信息、修改后 `git_diff` 与 `git_status` 正确反映。

### 5. 存储持久化与原子写
- 新 `JsonStorage` 实例（模拟应用重启）能读回上一实例写入的数据；delete 生效。
- 连续 20 次写入后文件是合法 JSON、无 `.part` 临时文件残留（`os.replace` 原子写生效）。

## 探索阶段"疑似问题"核查（均非框架 bug）
- `search_files('*.txt')` 报正则错误 —— pattern 是正则非 glob，用法错误。
- `JsonStorage.set('a.b'/'')` 被接受 —— `_validate_key` 照搬 PPX 只校验"是字符串"，点号 key 合法，属上游设计；不擅自加约束以免偏离照搬与破坏兼容。
- `select_asset` 是实例方法（传参方式错误）。
- NaN 值被 `BridgeError` 拒绝 —— 正确功能。
- CLI `icon` 命令手工脚本的 `/tmp` 路径在 Windows Python 下映射失败 —— 核验脚本路径问题，非框架问题；真实 PIL 图标生成已由 `test_untested_paths.py` 覆盖。

## 结论
功能测试覆盖跨进程互斥、ripgrep 搜索、安全边界、真实 git、存储持久化/原子写共 8 项，
全部通过；配合既有功能测试形成完整功能面。UI/API/联调/功能四类测试均未发现新框架 bug，
探索阶段的疑似问题都是用法错误或照搬上游的既定设计。遵循"照搬优先、非必要不自造"，
没有为了测试好看而改动正确的照搬代码。

已知设计取舍（非缺陷）：`JsonStorage` 的 key 仅校验为字符串（PPX 原样），
`mcp_tools` 路径穿越以抛异常方式拒绝（FastMCP 会转成工具错误返回给 agent）——均为上游既定行为。
