## 0.2.1 — 更新流两处真实缺陷修复（ApplicationUpdater）（2026-12-11）

**缺陷 1：`_cancelled` 标志残留污染下一次下载**（`update/application_update.py`）

`cancel()` 会 `self._cancelled.set()`（实例级 `threading.Event`）。用户中途取消
一次下载后，`download()` 顶部虽有 `self._cancelled.clear()`，但 `cancel()` 与下一次
`download()` 之间若再次被调用（或上一次 download 的 chunk 循环在返回前没复位），
下一轮下载会在**第一个 chunk 循环检查**就抛 `_DownloadCancelled`，表现为「没下载
任何字节就取消」。0.2.1 在 `download()` 的成功/取消路径返回前统一复位
`self._cancelled`（仅当 `code in (0, -2)`），彻底隔离取消状态。

**缺陷 2：`_get_release()` 未校验 release_url scheme**（`update/application_update.py`）

`settings.application_update.release_url` 是用户配置的 TOML 值。若填成相对路径、
`file://` 或 `ftp://`，`httpx.get` 会抛不透明的 `UnsupportedProtocol` 或直接读本地
文件。0.2.1 在 `httpx.get` 前用 `urlsplit` 白名单校验 scheme ∈ {http, https}，
其它一律返回 `{status: False, msg: "releaseUrl 必须是 http/https 绝对地址"}`，
让错误可诊断、不依赖网络栈报错。

**测试**（`tests/test_update_flow.py`，2 条判据，RED→GREEN）：
- `download()` 在 cancel 污染后必须能干净重启（不复位则转红）；
- `_get_release()` 拒 `file://`/相对/`ftp://`/空 URL（放行合法 https）。

全量：`329 passed, 2 skipped`（0.2.0 基线）→ 加 2 条后 `331 passed, 2 skipped`。

# 0.2.0 安全加固（open_path 路径穿越/shell 注入 + macOS bundle id 命名空间）

## 背景

0.1.x 的 `SystemService.open_path` 把任意字符串直接喂给 `os.startfile` /
`subprocess.call`，且 macOS 桌面项 bundle id 只用应用显示名拼出
`com.fasthtml_desktop.<slug>`，两个同名应用会互相顶掉。

## 修复

### `services/system.py` — open_path 三层加固

1. **路径穿越**：归一化后含 `..` 段即拒绝（`BridgeError(INVALID_PARAMS)`），
   防止 `../../Windows/...` 之类的 storage 目录逃逸。
2. **Windows shell 元字符白名单**：`os.startfile` 内部走 ShellExecute 命令行
   构造，含 `< > & | ^ % " 空格` 或控制字符时可能被解释执行。改用白名单
   （字母数字 `/ _ . - : \` 与空格）拒绝其它一切字符。
3. **非 http/https/file 的 URI scheme 拒绝**：`javascript:`、`data:` 等
   被拒（用「长度>1 且不在白名单」精确命中，不误伤 Windows 盘符 `c:`）。

### `desktop/entries.py` — macOS bundle id 命名空间

`create_entry(..., identifier="com.example")` 把 bundle id 改为
`<identifier>.<slug>`，默认仍 `com.fasthtml_desktop`（向后兼容），
避免两个同名应用在 LaunchServices 里按 `CFBundleIdentifier` 去重时互顶。

## 测试

`tests/test_security_open_path.py` 6 条判据（RED→GREEN）：

- 穿越拒绝、Windows 元字符拒绝（含 startfile 不可达守卫）、
  `javascript:`/`data:`/`ftp://` scheme 拒绝、`https://` 与 `file://` 放行。
- macOS bundle id 用传入 identifier，默认 `com.fasthtml_desktop` 不变。

全量：`323 passed, 2 skipped`（基线）→ 加 6 条后 `329 passed, 2 skipped`。
