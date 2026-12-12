"""Core API registry and capability gate (0.2.46 god-object split, G05).

Extracted from ``Application`` in 0.2.46: before this, the 18-method dict
and the group-gating logic lived inline in ``application.py``, coupling
the concrete handler wiring to the class. Tauri separates the IPC
dispatcher from the application; this module does the same.

The registry itself is data — a dict of fully-qualified names to callables
— so it is trivially testable without building a full ``Application``.
The gate (0.2.41) keys on the dotted prefix, so the same logic applies
whether the name comes from the core dict or a plugin's namespace.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence


def build_core_api_registry(
    *,
    system: Any,
    storage: Any,
    application_updater: Any,
) -> dict[str, Callable[..., Any]]:
    """Return the fully-qualified ``{name: handler}`` map for the core API.

    The returned dict is the single source of truth for "what does the
    framework expose". ``Application`` keeps only a delegate method that
    calls this, so the god-object split can grow further without touching
    the wiring (0.2.46 G05 slice 2/3).

    The 18 entries, grouped by namespace (capability group, 0.2.41):

      * ``system`` (6)   — get_app_info, get_owner, open_path, the three dialogs
      * ``window`` (6)   — get_state, minimize, maximize, restore, toggle, close
      * ``storage`` (3)  — get, set, delete
      * ``applicationUpdate`` (3) — check, download, cancel
    """
    return {
        "system.getAppInfo": system.get_app_info,
        "system.getOwner": system.get_owner,
        "system.openPath": system.open_path,
        "system.openFileDialog": system.open_file_dialog,
        "system.saveFileDialog": system.save_file_dialog,
        "system.selectDirectory": system.select_directory,
        "window.getState": system.get_window_state,
        "window.minimize": system.minimize_window,
        "window.maximize": system.maximize_window,
        "window.restore": system.restore_window,
        "window.toggleFullscreen": system.toggle_fullscreen,
        "window.close": system.close_window,
        # 0.2.91: geometry writers (the read side is window.getState above).
        "window.setSize": system.set_window_size,
        "window.setPosition": system.set_window_position,
        # 0.2.94: explicit fullscreen setter (idempotent; toggle stays for flips).
        "window.setFullscreen": system.set_window_fullscreen,
        # 0.2.97: which monitor hosts a window (geometry read face).
        "window.getMonitor": system.get_window_monitor,
        # 0.2.98: the full monitor list (getMonitor's list twin).
        "window.getAllMonitors": system.get_all_monitors,
        # 0.2.99: move a window to the center of a chosen monitor.
        "window.setMonitor": system.set_window_monitor,
        "storage.get": storage.get,
        "storage.set": storage.set,
        "storage.delete": storage.delete,
        "applicationUpdate.check": application_updater.check,
        "applicationUpdate.download": application_updater.download,
        "applicationUpdate.cancel": application_updater.cancel,
    }


def gate_names(
    names: Mapping[str, Any],
    core_api: set[str] | None,
) -> list[str]:
    """Filter *names* by the 0.2.41 capability gate.

    ``core_api=None`` allows everything (the default). A set of group names
    (the dotted prefix of each full name) lets only matching entries
    through. Returns the list of KEYS to register, in dict order.
    """
    if core_api is None:
        return list(names)
    return [n for n in names if n.split(".", 1)[0] in core_api]