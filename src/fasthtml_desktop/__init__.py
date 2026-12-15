"""FastHTML-Desktop public API.

PyWebView (native OS WebView) + FastHTML/FastAPI (UI & HTTP) + FastMCP (agent
tools) + PyInstaller (packaging), assembled from proven open-source code.
Heavy/optional machinery is imported lazily so a plain import stays cheap.
"""

from __future__ import annotations

import importlib

from .settings import Settings, SettingsError

__version__ = "0.2.154"

_LAZY = {
    "Application": ".application",
    "Bridge": ".bridge",
    "BridgeError": ".bridge",
    "api_method": ".bridge",
    "JavascriptAPI": ".bridge",
    "InstanceLock": ".instance",
    "JsonStorage": ".storage",
    "SystemService": ".services",
    "create_application": ".runtime",
    "run_project": ".runtime",
    "resource_path": ".paths",
    "app_data_path": ".paths",
    "build_mcp_server": ".mcp.server",
    "ROLES": ".mcp.roles",
    "create_ui": ".ui",
    "WindowChrome": ".desktop.window_chrome",
    "create_entry": ".desktop.entries",
    "remove_entry": ".desktop.entries",
    "entry_exists": ".desktop.entries",
    "SDUINode": ".sdui",
    "node": ".sdui",
    "register_sdui_provider": ".sdui",
    "get_sdui_provider": ".sdui",
    "list_sdui_providers": ".sdui",
    # 0.2.120: headless SDUI tree dump (rune-parity verification surface).
    "dump_tree": ".sdui",
    "dump_provider": ".sdui",
    # 0.2.121: reactive state->view binding (R2 first slice).
    "ReactiveProvider": ".sdui",
    "register_reactive_provider": ".sdui",
    "get_reactive_provider": ".sdui",
    "list_reactive_providers": ".sdui",
    # 0.2.124: headless tree queries (R3 second slice).
    "find_nodes": ".sdui",
    "node_at": ".sdui",
    # 0.2.43: the plugin/extension system (Tauri plugin parity).
    "Plugin": ".plugin",
}


def __getattr__(name: str) -> object:
    mod = _LAZY.get(name)
    if mod is None:
        raise AttributeError(f"module 'fasthtml_desktop' has no attribute {name!r}")
    value = getattr(importlib.import_module(mod, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_LAZY))


__all__ = ["__version__", "Settings", "SettingsError", "Application", "Bridge",
           "BridgeError", "api_method", "JavascriptAPI", "InstanceLock",
           "JsonStorage", "SystemService", "create_application", "run_project",
           "resource_path", "app_data_path", "build_mcp_server", "ROLES", "create_ui",
           "WindowChrome", "create_entry", "remove_entry", "entry_exists",
           "SDUINode", "node", "register_sdui_provider", "get_sdui_provider",
           "list_sdui_providers", "dump_tree", "dump_provider",
           "ReactiveProvider", "register_reactive_provider",
           "get_reactive_provider", "list_reactive_providers",
           "find_nodes", "node_at", "Plugin"]
