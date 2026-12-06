# FastHTML-Desktop — Source Provenance / 代码来源清单

FastHTML-Desktop is an **assembly framework**. It does not invent its core machinery;
it vendors and adapts source code from established open-source projects, then
wires them together with FastHTML + FastAPI + FastMCP + PyWebView + PyInstaller.

Every borrowed file keeps its upstream attribution in a header comment. This
file maps each component to its origin so the lineage is auditable.

## License

The whole FastHTML-Desktop repository is distributed under a **single license:
AGPL-3.0-only**. This is the one license that satisfies all upstreams:

| Upstream | License | Compatible with AGPL-3.0 repo? |
|---|---|---|
| kuailexiaozixin/PPX | AGPL-3.0 | Yes — same license (strong copyleft requires it) |
| kuailexiaozixin/wesktop | MIT | Yes — MIT permits redistribution inside AGPL with notice |
| electron/electron | MIT | Yes — architecture reference only, no code copied |
| tauri-apps/tauri | MIT / Apache-2.0 | Yes — architecture reference only, no code copied |
| FastAPI / FastHTML / FastMCP / pywebview / PyInstaller | MIT / BSD | Yes — runtime dependencies |

PPX's AGPL-3.0 is the binding constraint: any repository containing its code
must be AGPL-3.0. MIT notices are preserved verbatim in the files that carry
them.

## Component → upstream mapping

| FastHTML-Desktop module | Borrowed from | What was taken |
|---|---|---|
| `src/fasthtml_desktop/bridge/` | PPX `ppx_py/bridge.py` | `Bridge`, `JavascriptAPI`, `api_method`, RPC envelope, error codes, async resolution |
| `src/fasthtml_desktop/instance.py` | PPX `ppx_py/instance.py` | `InstanceLock` cross-platform single-instance lock |
| `src/fasthtml_desktop/settings.py` | PPX `ppx_py/settings.py` | typed TOML settings, validation, path resolution |
| `src/fasthtml_desktop/paths.py` | PPX `ppx_py/paths.py` | `resource_path` / `app_data_path` traversal guard |
| `src/fasthtml_desktop/services/system.py` | PPX `ppx_py/services/system.py` | built-in OS/window/dialog APIs |
| `src/fasthtml_desktop/storage/json_store.py` | PPX `ppx_py/storage/json_store.py` | atomic JSON key/value storage |
| `src/fasthtml_desktop/pkg/spec.py` | PPX `ppx_py/packaging/spec.py` | PyInstaller spec generation |
| `src/fasthtml_desktop/commands/build.py` | PPX `ppx_py/commands/build.py` | build command flow (now wires create_installer) |
| `src/fasthtml_desktop/commands/doctor.py` | PPX `ppx_py/commands/doctor.py` | environment/dependency check |
| `src/fasthtml_desktop/project.py` | PPX `ppx_py/project.py` | project root + settings loading |
| `src/fasthtml_desktop/runtime.py` | PPX `ppx_py/runtime.py` | create_application / run_project bootstrap |
| `src/fasthtml_desktop/commands/icon.py` | PPX `ppx_py/commands/icon.py` | 3-platform icon generation |
| `src/fasthtml_desktop/pkg/installer.py` | PPX `ppx_py/packaging/installer.py` | 3-platform installer create + verify |
| `src/fasthtml_desktop/update/application_update.py` | PPX `ppx_py/update/application_update.py` | application self-update (check/download/verify/cancel) |
| `src/fasthtml_desktop/cli.py` | PPX `ppx_py/cli.py` | argparse CLI structure |
| `src/fasthtml_desktop/desktop/runtime_bridge.py` | wesktop `desktop.py` + `runtime_bridge.py` | startup handshake, build-id reload, focus poll |
| `src/fasthtml_desktop/desktop/entries.py` | wesktop `entries.py` | cross-platform desktop shortcuts (.desktop/.app/.lnk) |
| `src/fasthtml_desktop/desktop/window_chrome.py` | wesktop `desktop.py` WindowChrome | window frame/shape/geometry dataclass |
| `src/fasthtml_desktop/sdui.py` | wesktop `sdui.py` | 40 SDUI Pydantic primitives + provider registry |
| `src/fasthtml_desktop/mcp/roles.py` | wesktop `mcp.py` | role registry (implementor/auditor/reviewer/deployer) + least-privilege default |
| `src/fasthtml_desktop/mcp_tools/*.py` (9 modules) | wesktop `mcp_tools/` | filesystem/git/ask_user/deployment/review/testing tools + _http/_paths helpers |
| `src/fasthtml_desktop/ui/` | fasthtml-desktop skill `integration-patterns.md` | server-first + pywebview shell + daemon-thread exit pattern |
| `src/fasthtml_desktop/mcp/server.py` | fastmcp skill | `FastMCP` tool/resource registration + built-in tool wiring |
| `src/fasthtml_desktop/application.py` | PPX `application.py` + wesktop `desktop.py` | lifecycle assembly, FastHTML UI + mounted FastAPI /api |

## Architecture references (design borrowed, no code copied)

- **electron/electron** — main/renderer process split, context-isolated bridge,
  capability model → reflected in FastHTML-Desktop's Bridge allow-list + capability gates.
- **tauri-apps/tauri** — system WebView (no bundled Chromium), WRY/TAO, command
  allow-list, plugins (Rust + glue + JS API) → reflected in OS WebView choice,
  capability gates, and the three-part tool structure.

See `docs/ARCHITECTURE-MAPPING.md` for the per-component correspondence report.
