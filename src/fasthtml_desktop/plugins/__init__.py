"""First-party plugins shipped with the framework (Tauri plugin-parity ecosystem).

Tauri ships official plugins (sql, store, http, fs, dialog, notification,
tray-icon, …). Before 0.2.57 the plugin *system* existed (0.2.43) but shipped
with no plugin — the extension point was proven by tests, not by a real
capability. This package is the framework's first official plugin set:

* :class:`ClipboardPlugin` (0.2.58) — ``clipboard.read/write/clear`` over stdlib
  tkinter, so installing the framework never grows;
* :class:`SqlitePlugin` (0.2.57) — ``sql.open/execute/query/close`` over stdlib
  sqlite3, with the path guard and parameterised-query discipline;
* :class:`NotificationPlugin` (0.2.59) — ``notify.send/capability`` over
  subprocess to the OS's own notifier (toast / notify-send / osascript), with
  an honest capability probe when the toolchain is missing;
* :class:`ShortcutPlugin` (0.2.60) — ``shortcut.register/unregister/list``
  over the OPTIONAL ``pynput`` dependency (a cross-process keyboard hook cannot
  be stdlib-only), same optional-extra contract as ``signing`` (0.2.54).
"""
from __future__ import annotations

from .clipboard_plugin import ClipboardPlugin
from .desktop_entry_plugin import DesktopEntryPlugin
from .dialog_plugin import DialogPlugin
from .filesystem_plugin import FilesystemPlugin
from .http_plugin import HttpPlugin
from .icon_plugin import IconPlugin
from .notification_plugin import NotificationPlugin
from .process_plugin import ProcessPlugin
from .shortcut_plugin import ShortcutPlugin
from .signing_plugin import SigningPlugin
from .sqlite_plugin import SqlitePlugin
from .tray_plugin import TrayPlugin

__all__ = ["ClipboardPlugin", "DesktopEntryPlugin", "DialogPlugin", "FilesystemPlugin",
           "HttpPlugin", "IconPlugin", "NotificationPlugin", "ProcessPlugin",
           "ShortcutPlugin", "SigningPlugin", "SqlitePlugin", "TrayPlugin"]