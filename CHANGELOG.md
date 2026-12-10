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
