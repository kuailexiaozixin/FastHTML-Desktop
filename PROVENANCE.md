# DeskForge — Source Provenance / 代码来源清单

DeskForge is an **assembly framework**. It does not invent its core machinery;
it vendors and adapts source code from established open-source projects, then
wires them together with FastHTML + FastAPI + FastMCP + PyWebView + PyInstaller.

Every borrowed file keeps its upstream attribution in a header comment. This
file maps each component to its origin so the lineage is auditable.

## License

The whole DeskForge repository is distributed under a **single license:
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

| DeskForge module | Borrowed from | What was taken |
|---|---|---|
| `src/deskforge/bridge/` | PPX `ppx_py/bridge.py` | `Bridge`, `JavascriptAPI`, `api_method`, RPC envelope, error codes, async resolution |
| `src/deskforge/instance.py` | PPX `ppx_py/instance.py` | `InstanceLock` cross-platform single-instance lock |
| `src/deskforge/settings.py` | PPX `ppx_py/settings.py` | typed TOML settings, validation, path resolution |
| `src/deskforge/paths.py` | PPX `ppx_py/paths.py` | `resource_path` / `app_data_path` traversal guard |
| `src/deskforge/services/system.py` | PPX `ppx_py/services/system.py` | built-in OS/window/dialog APIs |
| `src/deskforge/storage/json_store.py` | PPX `ppx_py/storage/json_store.py` | atomic JSON key/value storage |
| `src/deskforge/pkg/spec.py` | PPX `ppx_py/packaging/spec.py` | PyInstaller spec generation |
| `src/deskforge/commands/build.py` | PPX `ppx_py/commands/build.py` | build command flow |
| `src/deskforge/cli.py` | PPX `ppx_py/cli.py` | argparse CLI structure |
| `src/deskforge/desktop/runtime_bridge.py` | wesktop `desktop.py` + `runtime_bridge.py` | startup handshake, build-id reload, focus poll |
| `src/deskforge/desktop/single_instance.py` | wesktop `desktop.py` | window markers / cross-process refcounting concept |
| `src/deskforge/mcp/roles.py` | wesktop `mcp.py` | role registry (implementor/auditor/reviewer/deployer) + least-privilege default |
| `src/deskforge/ui/` | fasthtml-desktop skill `integration-patterns.md` | server-first + pywebview shell + daemon-thread exit pattern |
| `src/deskforge/mcp/server.py` | fastmcp skill | `FastMCP` tool/resource registration |
| `src/deskforge/app.py` | PPX `application.py` + wesktop `desktop.py` | lifecycle assembly, adapted to serve FastHTML/FastAPI |

## Architecture references (design borrowed, no code copied)

- **electron/electron** — main/renderer process split, context-isolated bridge,
  capability model → reflected in DeskForge's Bridge allow-list + capability gates.
- **tauri-apps/tauri** — system WebView (no bundled Chromium), WRY/TAO, command
  allow-list, plugins (Rust + glue + JS API) → reflected in OS WebView choice,
  capability gates, and the three-part tool structure.

See `docs/ARCHITECTURE-MAPPING.md` for the per-component correspondence report.
