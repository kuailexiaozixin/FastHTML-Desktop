# FastHTML-Desktop

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](LICENSE)

**A lean, full-stack Python desktop application framework — everything is a plugin.**

FastHTML-Desktop assembles proven open-source code into one coherent framework built on
**PyWebView + FastHTML + FastAPI + FastMCP + PyInstaller**. The native window uses
the OS's own WebView — no bundled Chromium, no JavaScript build step required.
Tauri's capability / security / engineering surface is the benchmark, and the framework is being built
in its image: every capability — including the framework's own — is a plugin.

> FastHTML-Desktop is an *assembly framework*: its core machinery is vendored from
> established projects (PPX, wesktop) and wired together with FastHTML/FastAPI/
> FastMCP. Every borrowed file carries upstream attribution. See
> [PROVENANCE.md](PROVENANCE.md) and
> [docs/ARCHITECTURE-MAPPING.md](docs/ARCHITECTURE-MAPPING.md).

## Why FastHTML-Desktop

| | FastHTML-Desktop | Electron | Tauri |
|---|---|---|---|
| Language | Python | JavaScript | Rust |
| Runtime | System WebView + CPython | Bundled Chromium + Node | System WebView + Rust binary |
| UI | FastHTML (server-rendered, HTMX) | React/Vue/etc. | Any web framework |
| Local API | FastAPI (ASGI, OpenAPI) | Node IPC | Rust commands |
| Agent tools | FastMCP (role-filtered) | — | — |
| Bundle | ~tens of KB + deps | 150 MB+ | tiny (compiled Rust) |

## Install

**FastHTML-Desktop is NOT published to PyPI yet**, and there are no GitHub
releases. `pip install fasthtml-desktop` will fail — that is expected.
Install from source:

```bash
git clone https://github.com/kuailexiaozixin/FastHTML-Desktop.git
cd FastHTML-Desktop
pip install -e .                  # core (FastHTML + FastAPI + pywebview + packaging + pydantic)
pip install -e ".[all]"           # + FastMCP, PyInstaller + all plugin extras
```

Optional extras unlock individual plugins: `.[signing]` (Ed25519),
`.[shortcuts]` (global hotkeys), `.[tray]` (system tray). Everything else
works on the standard library plus the core dependencies.

> The distribution name is `fasthtml-desktop` (hyphen) but the import name is
> `fasthtml_desktop` (underscore). FastHTML itself is published as
> `python-fasthtml` (import `fasthtml`) — do not `pip install fasthtml`.

## Quick start

```bash
forge new MyApp
cd my-app
forge dev        # local FastHTML UI + FastAPI /api server + native window
```

Business logic lives in `api/api.py`; only `@api_method`-decorated functions are
exposed to the browser and to MCP agents:

```python
from fasthtml_desktop import api_method

# Module-level functions with a namespaced RPC name (required).
@api_method("user.greet")
def greet(name: str = "world") -> dict:
    return {"message": f"Hello, {name}"}
```

From the browser, use the injected `forge.call()` bridge:

```javascript
const data = await forge.call("user.greet", { name: "Loomy" });
// -> { message: "Hello, Loomy" }   (rejects with PpxError on failure)
```

Every RPC reply on the raw Python bridge is a JSON envelope:
`{ ok, data, error: { code, message } | null, requestId }`. Stable error codes:
`METHOD_NOT_FOUND`, `INVALID_PARAMS`, `INVALID_RESULT`, `INTERNAL_ERROR`.

## The `forge` command

`forge` is this framework's developer CLI (`forge = "fasthtml_desktop.cli:main"` in
`pyproject.toml`) — the equivalent of Electron's `electron-forge`. It spans the whole
project lifecycle:

| Command | What it does | Tauri equivalent |
|---|---|---|
| `forge new <name> [--directory DIR]` | Scaffold an app from the bundled template | `create-tauri-app` |
| `forge dev` | Start the local ASGI server + native window (live reload) | `tauri dev` |
| `forge build [--console]` | PyInstaller package, then the platform installer (exe/dmg, or deb/appimage/rpm on Linux), verified | `tauri build` |
| `forge icon <square image> [--output DIR]` | Generate the three platforms' icons from one master image | `tauri icon` |
| `forge doctor [--json]` | Environment + dependency health check | `tauri info` |

```bash
$ forge new "My App"        # → creates my-app/ (forge.toml + api/api.py + main.py)
$ cd my-app && forge dev    # → native window on http://127.0.0.1:<port>
$ forge build               # → build/My App-V1.0.0_Windows.exe
```

Failures that a user can act on (missing `forge.toml`, a single-instance app already
running, a missing packaging asset) are reported as one actionable `[失败] …` line with
a non-zero exit code, not a traceback.

## Extensibility: everything is a plugin

Like Tauri's `tauri-plugin-*` crates, capabilities are extensible — no framework
edit required. A plugin owns a namespace that doubles as its **RPC prefix** and
its **capability group**, so it's gated by the same `core_api` mechanism as the
built-in APIs:

```python
from fasthtml_desktop import Application, Plugin

class Tray(Plugin):
    name = "tray"                      # namespace == capability group
    def commands(self):
        return {"toggle": self.toggle}
    def on_event(self, event, *args):
        if event == "closing":
            self.remember_visibility()

app = Application(settings, plugins=[Tray()], core_api=["storage", "tray"])
# → tray.toggle is registered AND gated; lifecycle events
#   (startup/shown/closing/minimized/maximized/restored/resized) reach
#   Tray.on_event automatically, per window label where applicable.
```

A plugin can never squat a built-in namespace or register a dotted command name
(it owns exactly one namespace). Your own `@api_method` methods are never gated:
they are your app's contract.

### Official plugins

Twelve first-party plugins ship with the framework (all behind the same gate):

| Namespace | What | Extra |
|---|---|---|
| `sql` | Confined SQLite (parameterized queries only) | — |
| `clipboard` | Read/write the OS clipboard | — |
| `notify` | OS notifications (toast / notify-send / osascript) | — |
| `shortcut` | Global hotkeys | `.[shortcuts]` |
| `desktop` | Linux `.desktop` entries | — |
| `http` | Scoped HTTP client (deny-by-default origin allowlist) | — |
| `signing` | Ed25519 sign/verify (text + base64) | `.[signing]` |
| `icon` | Generate platform icons from a master image | Pillow |
| `fs` | Confined file operations + debounced directory watch | — |
| `tray` | System-tray icon with menu | `.[tray]` |
| `dialog` | File/save/directory dialogs | — |
| `process` | Allowlisted subprocesses: run, spawn with streaming stdout/stderr/exit events, writable stdin, and process-group kill (no grandchildren survive `closing`) | — |

The Windows toast route is **frozen-app honest** (0.2.136): inside a packaged
build it probes the WinRT toast runtime and hands `CreateToastNotifier` the
app's AppUserModelID (never the notification title). A frozen failure raises
a diagnostic that names `appUserModelID` instead of reporting `{"sent": true}`.

### Pluggable seams everywhere

Beyond RPC plugins, every framework-internal choice is a registry you can
extend or replace: the RPC core API itself, `forge` subcommands, desktop
entries, SDUI providers and primitives, MCP tools, installer formats
(deb/appimage/rpm), PyInstaller spec templates, build backends, dev runners,
single-instance guards, and app factories. Unknown names always fail loudly
listing what is available — never a silent fallback.

## Security: capability-gated IPC (Tauri parity)

Like Tauri 2.0's capability files, the core API is gated:

```python
from fasthtml_desktop import Application

app = Application(settings)                      # default: all four groups
tight = Application(settings, core_api=["storage"])   # only storage.get/set/delete
locked = Application(settings, core_api=[])           # core API off; only your own
                                                             # @api_method methods remain
```

The same declaration works in `forge.toml`:

```toml
[capabilities]
enabled = ["storage"]
```

…and a per-window registry can NARROW the global set for one window (an
embedded webview rendering remote content gets less than your own UI).
Built-in groups: `system`, `window`, `storage`, `applicationUpdate` — 24
commands in total today. A gated-out method returns `METHOD_NOT_FOUND` — no
half-registered stub. Default is permissive for backward compatibility;
tighten it whenever the window renders remote or third-party content.
See [docs/BENCHMARK.md](docs/BENCHMARK.md) §2/G01.

## Content Security Policy

Every 2xx page carries a self-only CSP (`script-src 'self'`, `style-src
'self' 'unsafe-inline'`, …). The bridge is served from `/__forge/bridge` so it
works under that policy (0.2.134). FastHTML's own default CDN assets
(htmx / fasthtml-js / surreal / css-scope, all on `cdn.jsdelivr.net`) are
blocked unless you open a narrow, explicit opt-in:

```toml
[csp]
allowFastHtmlCdn = true
```

This adds ONLY `https://cdn.jsdelivr.net` to the relevant directives — never
a wildcard, never "any https". Everything else still needs an explicit
per-window policy (see `docs/API-GUIDE.md`).

## Windows

Every window has a **label** and is addressable as such:
`forge.call("window.minimize", { window: "aux" })`, and `bridge.emit(event,
data, window="aux")` routes events to one window (`app.window` stays the
primary — the whole single-window contract is untouched).

The `window` group covers the full geometry surface: `getState`, `minimize`,
`maximize`, `restore`, `toggleFullscreen`, `close` — plus `setSize`
(host-screen clamped, write-through persisted), `setPosition`,
`setFullscreen` (explicit and idempotent, unlike the toggle), `getMonitor`,
`getAllMonitors` and `setMonitor` (center a window on a chosen screen).

Geometry **persists per label** (`__forge_window_state` for the primary,
`__forge_window_state:<label>` for the rest): size, position and maximized
state survive restarts, clamped to the current screen, with off-screen
positions discarded rather than opening an invisible window.

## Updates

`applicationUpdate.check/download` implement Tauri-shaped updates:
SHA-256 integrity always, optional **Ed25519 provenance** when
`[applicationUpdate] publicKey` is set (the release must publish a sibling
`<artifact>.sig`), and **channels** — `releaseUrl` may carry a `{channel}`
placeholder (`stable`/`beta`/…) substituted at check time; a non-stable
channel without the placeholder is a hard error, never a silent fallthrough
to the stable endpoint.

Scheduled checks are opt-in (`checkIntervalSeconds > 0`): a background
thread polls and emits `applicationUpdate.available` when something newer
exists, with exponential backoff on failure (capped at 8× the interval) and
an optional immediate first poll (`checkOnStartup`). Downloads emit
throttled `applicationUpdate.progress` events ending at a guaranteed 100%.

## MCP agents

Every `@api_method` becomes a FastMCP tool, filtered by role
(`implementor` / `auditor` / `reviewer` / `deployer`, least-privilege default):

```python
from fasthtml_desktop import Settings, build_mcp_server
server = build_mcp_server(Settings.load("forge.toml"), methods, role="auditor")
server.run()  # stdio or HTTP
```

## Packaging

```bash
forge build          # PyInstaller (spec generated in build/cache), then the installer
forge build --console
```

Linux format is configurable in `forge.toml` (`[packaging] linuxFormat =
"deb" | "appimage" | "rpm"`); spec templates, build backends, dev runners,
instance guards and app factories are all selectable plugin registries.
Installer artifacts are verified (header + Ed25519 signature when configured)
before `forge build` reports success.

## Architecture

See [docs/ARCHITECTURE-MAPPING.md](docs/ARCHITECTURE-MAPPING.md) for the
component-by-component correspondence with PPX, wesktop, Electron and Tauri.
`Application` is a thin orchestrator; logic lives in focused modules
(`plugin.py`, `core_api.py`, `lifecycle.py`, `runners.py`, `window_state.py`,
`windows.py`, `capabilities.py`, `csp.py`, `update/`, `pkg/`).

### Benchmarking against Tauri: the gap is closed

本框架以 [Tauri](https://github.com/tauri-apps/tauri) 的能力/安全/工程面为基准，
逐项收口。**唯一活文档是 [docs/BENCHMARK.md](docs/BENCHMARK.md)**（Tauri 历史轮次 §2/§3 保留为基线，现行目标 gpui + rune 见 §0）——
差距登记表（架构→模块→功能三层）、逐轮对标记录都在那里。
**当前状态（v0.2.100）**：架构层与模块层已全数收口，`gap_open = 0`，
`gap_closed = 28`；剩余为定位性差异（语言栈、单二进制分发、插件市场、测试栈），
非可关闭差距。完整测试套件：1,532 passed, 2 skipped。
历史测试报告与上游对照文档已移入 [docs/archive/](docs/archive/)（git mv，可查）。

## License

**AGPL-3.0-only.** FastHTML-Desktop vendors AGPL-licensed code from PPX, so the whole
repository is AGPL. MIT-licensed contributions (wesktop) retain their notices.
See [PROVENANCE.md](PROVENANCE.md).
