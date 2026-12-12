"""First-party plugins shipped with the framework (Tauri plugin-parity ecosystem).

Tauri ships official plugins (sql, store, http, fs, dialog, notification,
tray-icon, …). Before 0.2.57 the plugin *system* existed (0.2.43) but shipped
with no plugin — the extension point was proven by tests, not by a real
capability. This package is the framework's first official plugin set:

* :class:`ClipboardPlugin` (0.2.58) — ``clipboard.read/write/clear`` over stdlib
  tkinter, so installing the framework never grows;
* :class:`SqlitePlugin` (0.2.57) — ``sql.open/execute/query/close`` over stdlib
  sqlite3, with the path guard and parameterised-query discipline.

Each plugin here is an ordinary :class:`~fasthtml_desktop.Plugin` subclass that
an app opts into with ``Application(..., plugins=[SqlitePlugin()])``. Being a
plugin, it is gated by the same capability mechanism as the core API
(0.2.41/0.2.44/0.2.52): ``core_api=["sql"]`` grants exactly that plugin and
nothing else.
"""
from __future__ import annotations

from .clipboard_plugin import ClipboardPlugin
from .sqlite_plugin import SqlitePlugin

__all__ = ["ClipboardPlugin", "SqlitePlugin"]