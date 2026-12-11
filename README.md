# FastHTML-Desktop

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](LICENSE)

**A lean, full-stack Python desktop application framework.**

FastHTML-Desktop assembles proven open-source code into one coherent framework built on
**PyWebView + FastHTML + FastAPI + FastMCP + PyInstaller**. The native window uses
the OS's own WebView — no bundled Chromium, no JavaScript build step required.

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

**FastHTML-Desktop is NOT published to PyPI yet** (as of v0.1.0), and there are
no GitHub releases. `pip install fasthtml-desktop` will fail — that is expected.
Install from source:

```bash
git clone https://github.com/kuailexiaozixin/FastHTML-Desktop.git
cd FastHTML-Desktop
pip install -e .                  # core (FastAPI + pywebview + packaging + pydantic)
pip install -e ".[all]"           # + python-fasthtml, FastMCP, PyInstaller
```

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
| `forge build [--console]` | PyInstaller package, then the platform installer (exe/dmg/deb), verified | `tauri build` |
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

## Extensibility: the plugin system (对标 Tauri)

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
# → tray.toggle is registered AND gated; the two events `closing`/`shown`
#   reach Tray.on_event automatically.
```

Built-in capability groups: `system`, `window`, `storage`, `applicationUpdate`.
A plugin can never squat one of those names or register a dotted command name
(it owns exactly one namespace). Your own `@api_method` methods are never gated:
they are your app's contract.

## Security: capability-gated IPC (对标 Tauri)

Like Tauri 2.0's capability files, the core API is gated by default-off-when-unspecified:

```python
from fasthtml_desktop import Application

app = Application(settings)                      # default: all four groups
tight = Application(settings, core_api=["storage"])   # only storage.get/set/delete
locked = Application(settings, core_api=[])           # core API off; only your own
                                                            # @api_method methods remain
```

Groups: `system`, `window`, `storage`, `applicationUpdate`. A gated-out method returns
`METHOD_NOT_FOUND` — no half-registered stub. Your own `@api_method` methods are never
gated: they are your app's contract. Default is permissive for backward compatibility;
tighten it whenever the window renders remote or third-party content.
See [docs/TAURI-BENCHMARK.md](docs/TAURI-BENCHMARK.md) §2/G01.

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
forge build          # PyInstaller one-file-ish (spec generated in build/cache)
forge build --console
```

## Architecture

See [docs/ARCHITECTURE-MAPPING.md](docs/ARCHITECTURE-MAPPING.md) for the
component-by-component correspondence with PPX, wesktop, Electron and Tauri.

### 对标 Tauri：差距持续收口

本框架以 [Tauri](https://github.com/tauri-apps/tauri) 的能力/安全/工程面为基准，
逐项收口。**唯一活文档是 [docs/TAURI-BENCHMARK.md](docs/TAURI-BENCHMARK.md)**——
差距登记表（每轮更新状态）、逐轮对标记录、下一轮计划都在那里。
历史测试报告与上游对照文档已移入 [docs/archive/](docs/archive/)（git mv，可查）。

> 当前状态见对标文档 §2。每轮改完都要回那里更新登记表与记录，直到 `gap_open = 0`。

## License

**AGPL-3.0-only.** FastHTML-Desktop vendors AGPL-licensed code from PPX, so the whole
repository is AGPL. MIT-licensed contributions (wesktop) retain their notices.
See [PROVENANCE.md](PROVENANCE.md).
