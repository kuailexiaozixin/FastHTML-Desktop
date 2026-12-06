# UI Test Report — FastHTML-Desktop

UI 层 = FastHTML 服务端渲染（SSR）的 HTML + 注入到页面的 bridge JS 脚本。
本轮 UI 测试测的是"浏览器真正拿到并运行的东西"，不是源码字符串。
测试文件：`tests/test_ui.py`（10 项）。

## 测试分层

### 1. SSR DOM（FastHTML 服务端渲染）
- HTTP 200 + `text/html`。
- `<title>`、`<h1>`、`input#name`、`button`、`p#out` 正确渲染。
- 按钮 `onclick` 携带 `forge.call('user.greet', ...)` + `.then/.catch` 链 + DOM 取值/回填。
- bridge 脚本注入在 `<head>`（`<script` 出现在 `<body` 之前），保证 body 脚本执行前 `forge` 已定义。
- bridge 脚本 `node --check` 语法有效。

### 2. Bridge JS 行为（真实执行，node 模拟 pywebview）
提取**真实 HTML 里注入的脚本**，在 node 中以模拟 `window`/`window.pywebview.api` 执行，验证：
- 成功调用 resolve 出 `data`；requestId 透传（含 crypto.randomUUID 回退前的固定值）。
- 失败调用 reject `PpxError`，保留 `code` 与 `requestId`。
- `on(event, fn)` 订阅、`__forgeDispatch` 投递、退订生效。
- `ready()` 在 bridge 已就绪时立即 resolve。
- `window.forge` 被 `Object.freeze`，API 面只有 `call/on/ready/PpxError`。

> 旧 `test_bridge_js.py` 只做字符串包含匹配；本测试执行真实 JS 代码。

### 3. 脚手架首页端到端 UI
`forge new` 生成项目 → 直接加载生成的 `src/app.py` → `TestClient` 渲染首页 →
断言 title/h1/输入/按钮/bridge 脚本全部正确。验证用户真正拿到的界面。

### 4. Python emit → JS 订阅 跨语言联动
Python `Bridge.emit()` 产出注入 JS（`__forgeDispatch("progress", {...})`），
把这段 JS 喂给已执行 bridge 脚本、且用 `forge.on()` 订阅了 `progress` 的 node 环境，
验证订阅者真实收到数据（`pct: 42`）。这是两端契约的关键联动点。

### 5. SDUI 协议（UI 数据契约）
- 40 原语中代表原语序列化为 `{type, props, children?}` 形状（浏览器 renderer 期待）。
- `node()` 助手构造嵌套树。
- provider registry 的 async 契约：`(ui_tree, initial_state)` 二元组。

注：SDUI 的 renderer 在上游 wesktop 是 JS/dashboard 侧概念；本框架以 FastHTML SSR
为主，SDUI 作为可选数据协议层照搬，故不在此造 Python renderer（遵循非必要不自造）。

## 结论
UI 测试覆盖 SSR 结构、bridge JS 真实行为、脚手架首页端到端、跨语言事件联动、
SDUI 协议契约共 10 项，全部通过。探索阶段两处"疑似 bug"均为测试传错参数名
（SDUI 字段是 `content` 非 `text`），源码行为正确，无需改动。UI 层经得起真实执行检验。

UI 层唯一需要留意的设计取舍：页面默认依赖 4 个 jsDelivr CDN（htmx / fasthtml.js / surreal.js / css-scope-inline，由 FastHTML 的 fast_app 默认 hdrs 注入），
在**完全离线**环境首次加载会失败——这与"本地 HTTP 服务 + 系统 WebView"的定位相关，
属于 FastHTML 上游默认行为，记录为已知条件而非缺陷（本框架未改 FastHTML 的 hdrs 默认注入）。
