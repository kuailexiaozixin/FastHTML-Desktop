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

## License

**AGPL-3.0-only.** FastHTML-Desktop vendors AGPL-licensed code from PPX, so the whole
repository is AGPL. MIT-licensed contributions (wesktop) retain their notices.
See [PROVENANCE.md](PROVENANCE.md).
