# Architecture Mapping — four reference projects → FastHTML-Desktop

This report maps each reference project's architecture and components to the
corresponding part of FastHTML-Desktop. "Borrowed" means the actual source was carried
over (see PROVENANCE.md); "Pattern" means the design was followed but the code
is a different stack (Python vs JS/Rust).

---

## 1. kuailexiaozixin/wesktop (MIT)

**Architecture (post-extraction).** Two layers:
- **fastware** (upstream ASGI) — routing, SSE, middleware, DI, auth, server
  lifecycle (granian), features, error_log, audit, config, dev, MCP framework.
- **wesktop** (desktop layer) — `desktop.py` (pywebview native windows,
  single-instance checking, cross-process window refcounting, startup handshake),
  `entries.py` (desktop shortcuts), `sdui.py` (40 server-driven UI primitives),
  `cli.py` (strictcli diagnose/config), `mcp.py` + `mcp_tools/` (agent role
  registry + tool implementations), `runtime_bridge.py` (build-change reload).

Key conventions: pywebview lazy-imported so headless `serve()` never loads GUI;
15 re-export stubs forward to fastware; PEP 562 lazy attributes; window markers
coordinated through the filesystem for cross-process refcounting; least-
privilege default role (`auditor`).

**FastHTML-Desktop correspondence:**

| wesktop component | FastHTML-Desktop counterpart | Status |
|---|---|---|
| `desktop.py` window/handshake | `application.py` `_start_server` + `create_window` + `runtime_bridge.install_focus_poll` | Pattern + borrowed runtime_bridge |
| `runtime_bridge.py` | `desktop/runtime_bridge.py` | **Borrowed (MIT)** |
| `mcp.py` ROLES / DEFAULT_ROLE | `mcp/roles.py` ROLES / DEFAULT_ROLE | **Borrowed (MIT)** |
| `entries.py` shortcuts | `desktop/entries.py` | **Borrowed (MIT)** — later补全 |
| `sdui.py` 40 primitives | `sdui.py` (40 primitives + provider registry) | **Borrowed (MIT)** — later补全, 与 FastHTML SSR 互补 |
| `asgi.py`/`auth.py`/`sse.py` (fastware) | FastHTML app serves UI at root + mounted FastAPI sub-app at `/api` (OpenAPI/docs); FastMCP provides tools | Replaced by FastHTML+FastAPI coexistence / FastMCP |
| `cli.py` diagnose/config | `commands/doctor.py` + `cli.py` | Pattern |
| Lazy imports (PEP 562) | `fasthtml_desktop/__init__.py` `__getattr__` | Pattern |

---

## 2. kuailexiaozixin/PPX (AGPL-3.0)

**Architecture.** Two published packages:
- **ppx-py** (PyPI) — Python runtime, RPC server, window, storage, CLI, updater,
  PyInstaller + installers. Core: `bridge.py` (`@api_method` allow-list, requestId,
  stable error codes, JSON validation, async resolution), `application.py`
  (lifecycle + core API registration), `settings.py` (typed TOML validation),
  `instance.py` (single-instance lock), `paths.py` (traversal-guarded resource /
  app-data paths), `services/system.py` (built-in OS/window/dialog RPC),
  `storage/json_store.py` (atomic JSON KV), `runtime.py` (module import +
  bootstrap), `commands/{build,dev,doctor,icon,update}.py`, `packaging/spec.py`.
- **ppx-js** (npm) — waits for pywebview bridge, RPC calls, events, timeouts,
  errors, TS types.

RPC chain: Web → ppx-js (requestId/timeout) → pywebview `Bridge.call()` → ppx-py
allow-list → business `@api_method`. Framework updates never overwrite `api/`,
`gui/src/`, `ppx/assets/` (before/after digest check). Three-platform packaging.

**FastHTML-Desktop correspondence:**

| PPX component | FastHTML-Desktop counterpart | Status |
|---|---|---|
| `bridge.py` | `bridge/__init__.py` | **Borrowed (AGPL)** — full RPC contract |
| `application.py` | `application.py` | **Borrowed + adapted** (ASGI server instead of Vue dist) |
| `settings.py` | `settings.py` | **Borrowed (AGPL)** |
| `instance.py` | `instance.py` | **Borrowed (AGPL)** |
| `paths.py` | `paths.py` | **Borrowed (AGPL)** |
| `services/system.py` | `services/system.py` | **Borrowed (AGPL)** |
| `storage/json_store.py` | `storage/json_store.py` | **Borrowed (AGPL)** |
| `runtime.py` | `runtime.py` | **Borrowed + adapted** |
| `cli.py` | `cli.py` | **Borrowed + adapted** |
| `commands/build.py` | `commands/build.py` | **Borrowed (AGPL)** |
| `packaging/spec.py` | `pkg/spec.py` | **Borrowed (AGPL)** |
| `commands/doctor.py` | `commands/doctor.py` | **Borrowed + adapted** |
| `scaffold.py` + templates | `commands/new.py` + `templates/basic/` | Pattern (simplified copy-based scaffold) |
| `ppx-js` | `ui/__init__.py` bridge bootstrap | Pattern (FastHTML-side call helper) |
| `update/` self-updater | `update/application_update.py` + core plugin `applicationUpdate` | **Borrowed (AGPL) + extended** — carried after all: Ed25519 signing (0.2.54), channels & scheduling (0.2.82–0.2.96) |

---

## 3. electron/electron (MIT)

**Architecture.** Main process (Node.js, full OS access) + renderer processes
(Chromium, sandboxed). `contextBridge` + `ipcMain`/`ipcRenderer` form a
context-isolated IPC boundary; `contextIsolation` prevents renderer from
touching Node globals. Bundles Chromium (~150 MB+). Rich ecosystem:
BrowserWindow, Menu, Tray, electron-builder, auto-updater.

**FastHTML-Desktop correspondence:**

| Electron concept | FastHTML-Desktop counterpart | Status |
|---|---|---|
| Main process (Node, OS access) | Python process (`Application`, full CPython) | Pattern |
| Renderer process (Chromium) | OS WebView via pywebview (no bundled Chromium) | Pattern — deliberately leaner |
| contextBridge / IPC allow-list | `Bridge` `@api_method` allow-list + `JavascriptAPI` only exposes `call` | Pattern (borrowed PPX impl) |
| contextIsolation | only the RPC envelope crosses the boundary; no raw Python objects | Pattern |
| BrowserWindow / Menu / Tray | pywebview `create_window` + window.* RPC | Pattern |
| electron-builder / updater | PyInstaller `pkg/spec.py` + `commands/build.py` + `pkg/installer.py` (3-platform) + `update/application_update.py` | Borrowed (PPX), now fully wired |
| ~150 MB bundle | tens of KB framework + system WebView | Pattern (design goal) |

---

## 4. tauri-apps/tauri (MIT / Apache-2.0)

**Architecture.** Polyglot toolkit. Rust core (`tauri` + `tauri-build` +
`tauri-codegen` + `tauri-macros` + `tauri-runtime` + `tauri-runtime-wry` +
`tauri-utils`), built on **TAO** (window creation) and **WRY** (unified system
WebView abstraction). `@tauri-apps/api` (JS) + `@tauri-apps/cli` / `tauri-cli` +
`create-tauri-app`. Security via explicit **capability / permission** allow-list
and command registration; plugins are three-part (Rust code + glue + JS API).
Bundler produces `.app`/`.dmg`/`.deb`/`.rpm`/`.AppImage`/`.exe`/`.msi`; built-in
self-updater; no localhost HTTP server (native WebView protocol).

**FastHTML-Desktop correspondence:**

| Tauri component | FastHTML-Desktop counterpart | Status |
|---|---|---|
| TAO (window lib) | pywebview window layer | Pattern (Python equivalent) |
| WRY (system WebView abstraction) | pywebview OS WebView backends (WebView2/WKWebView/WebKitGTK) | Pattern |
| `tauri` Rust core | `application.py` lifecycle | Pattern |
| `tauri-build`/`codegen`/`macros` (compile-time config/assets) | `settings.py` (TOML) + `pkg/spec.py` (build-time) | Pattern |
| `@tauri-apps/api` (JS API) | FastHTML bridge bootstrap `ui/__init__.py` — ppx-js logic (requestId/timeout/PpxError/events) | Pattern (JS logic borrowed from PPX ppx-js) |
| Capability / permission allow-list | `settings.py` capability fields + `Bridge` allow-list + `mcp/roles.py` | Pattern (role layer borrowed from wesktop) |
| Three-part plugins (Rust+glue+JS) | `@api_method` business module + Bridge + MCP tool wrapper | Pattern |
| Bundler / self-updater | PyInstaller `pkg/spec.py` + `pkg/installer.py` (.exe/.dmg + configurable deb/appimage/rpm, verified) + `update/application_update.py` (check/download/SHA-256/cancel + channels/signing) | Borrowed (PPX), fully wired & extended |
| Native protocol (no localhost server) | local FastAPI server on 127.0.0.1 (design trade-off for FastHTML SSR) | Deliberate difference |

---

## Post-mapping evolution (0.2.41+)

The tables above record ORIGINS. Since the capability gate landed (0.2.41),
the framework evolved well past the borrowed skeleton; the living record is
[TAURI-BENCHMARK.md](TAURI-BENCHMARK.md). Headlines, each pinned by tests:

- **Capability gate** (0.2.41) + declarative `[capabilities]` (0.2.44) +
  per-window narrowing (0.2.52); `Bridge.emit(..., window=label)` (0.2.49).
- **God-object split** (G05, 0.2.45+): `Application` became a thin
  orchestrator — `plugin.py`, `core_api.py`, `lifecycle.py`, `runners.py`,
  `window_state.py`, `windows.py`, `capabilities.py`, `csp.py`, `pkg/`.
- **Everything is a plugin** (0.2.61+): the RPC core API itself became four
  plugins, then twelve pluggable seams (CLI commands, desktop entries, SDUI
  providers/primitives, MCP tools, installer formats, spec templates, build
  backends, dev runners, instance guards, app factories) and twelve official
  plugins (sql/clipboard/notify/shortcut/desktop/http/signing/icon/fs/tray/
  dialog/process).
- **Multi-window** (0.2.49+): label-addressed windows, per-label geometry
  persistence (0.2.89), write-through on the geometry writers (0.2.92).
- **Updater deepening**: Ed25519 provenance (0.2.54), channels (0.2.82),
  scheduled checks + backoff + checkOnStartup (0.2.87–0.2.96), numeric
  progress fields (0.2.95).
- **Window surface completion** (0.2.91–0.2.100): setSize (host-clamped),
  setPosition, setFullscreen, getMonitor / getAllMonitors / setMonitor.

---

## Summary of what is borrowed vs. composed

- **Borrowed source (AGPL):** PPX bridge, settings, instance, paths, system
  service, storage, runtime, CLI/build/spec/doctor/icon/installer/application_update,
  ppx-js bridge logic — the RPC + lifecycle + packaging + update core.
- **Borrowed source (MIT):** wesktop runtime_bridge, role registry, entries,
  window_chrome, sdui, mcp_tools (9 modules).
- **Composed glue (small):** `application.py` ASGI serving (FastHTML root + mounted
  FastAPI /api) + daemon-thread exit, `mcp/server.py` (FastMCP + built-in tool
  wiring), `ui/__init__.py` (FastHTML create_ui shell), CLI dispatch, template.
- **Pattern only (no code):** Electron process/IPC/isolation model; Tauri
  capability model, WRY/TAO system-WebView approach, plugin structure.
