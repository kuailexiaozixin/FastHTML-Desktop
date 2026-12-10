# Changelog

## 0.2.2 — 打包资源/标识符安全加固（3 处真实缺陷）（2026-12-11）

本轮审计 `pkg/installer.py` 与 `desktop/entries.py` 发现 3 个会被真实利用的缺陷，
全部以 RED→GREEN 判据 + 变异自证收口。

### 缺陷 1：`_windows` Inno Setup 脚本对 `&` 缺少转义（命令注入）

`_windows` 用 f-string 把 `settings.project.name` / `.version` / `.developer` /
`.website` 直接拼进 `.iss` 脚本（`q()` 只转义 `"`）。Inno Setup 预处理器里
`&` 是**转义字符**（`&` 后跟一个字符会被吃掉），未转义的 `&` 会让生成的脚本
行为偏离预期，且 `MyAppName` 含 `&` 时 `{{#MyAppName}}` 展开可能产生未定义符号。
0.2.2 的 `q()` 同时转义 `&`（Inno Setup 预处理器转义规则：先转义 `&`，再转义 `"`，
顺序不可反——先转 `"` 会引入 `&` 误伤，先转 `&` 保证 `"` 转义产物不被二次转义）。

### 缺陷 2：Linux `.desktop` / `control` 文件对元字符无校验

`_linux` 把 `settings.project.name` / `.description` / `.developer` 直接写进
`DEBIAN/control` 与 `*.desktop`。`Name=` 行含换行会**截断后续字段**（control
是逐行解析的），`Description=` 含换行会注入额外 control 字段。0.2.2 在写文件前
做单行校验：`name`/`developer`/`description` 含 `\n`/`\r`/`\0` 即抛
`PackagingError`（与 0.2.0 `settings._single_line` 口径一致，但这里作用于打包
路径而非 Settings.load，因为 settings 允许 description 为多行——打包必须单行）。

### 缺陷 3：macOS/Linux/Windows 桌面项 `name` 无路径穿越校验

`create_entry(name=...)` 把 `name` 直接拼进 `.desktop`/`.app`/`.lnk` 文件名
（`apps_dir / f"{name}.desktop"`）。`name="../../evil"` 会写到
`~/.local/share/applications/../../evil.desktop`（路径穿越），或创建任意位置的
可执行 launcher。0.2.2 在 `create_entry` 入口做 `name` 白名单：只允许字母数字
` _.-`，且不得为 `.`/`..`/空，否则 `ValueError`。

## 测试

`tests/test_packaging_security.py` 12 条判据（RED→GREEN，全部变异自证）：

- `q()` 转义 `&` 与 `"`（Inno Setup 预处理器口径）
- `_windows` 生成的 `.iss` 里 `&` 已转义
- Linux `control`/`.desktop` 拒绝 `Name`/`Description` 含换行（校验先于可执行文件查找）
- `create_entry` 拒绝 `../`、`..`、空、含 `\0`/`\n`/`\t`/`/` 的 name（8 个参数化用例）
- `create_entry` 接受合法 name（回归：不破坏 0.2.0 行为）

全量：`331 passed, 2 skipped`（0.2.1 基线）→ 加 12 条后 `343 passed, 2 skipped`。

## 0.2.1 — 更新流两处真实缺陷修复（ApplicationUpdater）（2026-12-11）

### 缺陷 1：`_cancelled` 标志残留污染下一次下载

`cancel()` 会 `self._cancelled.set()`（实例级 `threading.Event`）。用户中途取消
一次下载后，`download()` 顶部虽有 `self._cancelled.clear()`，但 `cancel()` 与下一次
`download()` 之间若再次被调用（或上一轮 chunk 循环检查时残留），下一轮下载会在
**第一个 chunk 检查点**就抛 `_DownloadCancelled`——表现为「没取任何字节就取消」。
0.2.1 在 `download()` 的 `code ∈ (0, -2)` 返回路径统一复位 `_cancelled`，
彻底隔离取消状态。

### 缺陷 2：`_get_release()` 未校验 release_url scheme

TOML 里的 `applicationUpdate.releaseUrl` 若填成相对路径/`file://`/`ftp://`，
`httpx.get` 要么抛不透明的 `UnsupportedProtocol`、要么直接读本地文件。
0.2.1 在请求前用 `urlsplit` 白名单 `scheme ∈ {http, https}` 闸门，其它一律
返回 `{status:False, msg:"releaseUrl 必须是 http/https 绝对地址"}`，错误可诊断。

### 测试

`tests/test_update_flow.py` 2 条判据（RED→GREEN，变异自证）：
- `download()` 在 cancel 污染后必须能干净重启
- `_get_release()` 拒 `file://`/相对/`ftp://`/空 URL，放行合法 https

全量：`329 passed, 2 skipped`（0.2.0 基线）→ 加 2 条后 `331 passed, 2 skipped`。

## 0.2.0 安全加固（open_path 路径穿越/shell 注入 + macOS bundle id 命名空间）