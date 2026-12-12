"""Official plugin: native desktop entries and launchers (``desktop`` namespace).

Before 0.2.63 the desktop-integration surface (``desktop/entries.py``:
``create_entry`` / ``create_launcher`` / ``remove_entry`` / ``entry_exists`` /
``launcher_name`` / ``launcher_path``) was a set of bare module functions —
reachable from Python but not from the app's JavaScript UI. Tauri exposes the
corresponding capability as the ``desktop-integration`` plugin, and this is the
same thing expressed through 0.2.43's plugin protocol.

As a plugin, the surface is:

* gated exactly like any other capability group (0.2.41/0.2.44/0.2.52):
  ``core_api=["desktop"]`` grants ONLY this integration;
* callable from the UI via ``forge.call("desktop.createEntry", {name, command,
  icon?, comment?, identifier?})``;
* validated at the plugin boundary, not just at the underlying function
  (0.2.35's lesson: an unvalidated parameter crashes the bridge's
  INTERNAL_ERROR envelope, which is a worse error than a plugin-level
  INVALID_PARAMS).

The platform functions themselves are unchanged — the plugin is a thin,
validated RPC veneer, not a rewrite of the integration logic.
"""
from __future__ import annotations

from typing import Any, Mapping

from ..bridge import BridgeError
from ..desktop import entries as _entries
from ..plugin import Plugin


def _require_text(value: Any, field: str) -> str:
    """Shared single-line non-empty string check (0.2.35 discipline)."""
    if not isinstance(value, str) or not value.strip():
        raise BridgeError("INVALID_PARAMS", f"{field} 必须是非空字符串，得到 {value!r}")
    return value.strip()


class DesktopEntryPlugin(Plugin):
    """Native desktop entries (.desktop/.app/.lnk) and POSIX launchers."""

    name = "desktop"

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        return {
            "createEntry": self._create_entry,
            "removeEntry": self._remove_entry,
            "entryExists": self._entry_exists,
            "createLauncher": self._create_launcher,
            "removeLauncher": self._remove_launcher,
            "launcherName": self._launcher_name,
            "launcherPath": self._launcher_path,
        }

    # --- the RPC boundary (validation lives here) ---------------------------------

    def _create_entry(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        name = _require_text(kwargs.get("name"), "name")
        command = _require_text(kwargs.get("command"), "command")
        icon = kwargs.get("icon")
        comment = kwargs.get("comment") or ""
        identifier = kwargs.get("identifier") or "com.fasthtml_desktop"
        # 0.2.24's platform checks reject control chars in every field anyway;
        # this check is only about the TYPE of the optional values, so a caller
        # passing a list/dict gets an actionable message instead of a TypeError.
        if icon is not None and not isinstance(icon, (str, bytes)):
            raise BridgeError("INVALID_PARAMS", f"icon 必须是路径字符串或 null，得到 {type(icon).__name__}")
        if not isinstance(comment, str):
            raise BridgeError("INVALID_PARAMS", f"comment 必须是字符串，得到 {type(comment).__name__}")
        if not isinstance(identifier, str):
            raise BridgeError("INVALID_PARAMS", f"identifier 必须是字符串，得到 {type(identifier).__name__}")
        path = _entries.create_entry(
            name, command,
            icon=icon, comment=comment, identifier=identifier,
        )
        return {"path": str(path)}

    def _remove_entry(self, *args: Any, **kwargs: Any) -> bool:
        return _entries.remove_entry(_require_text(kwargs.get("name"), "name"))

    def _entry_exists(self, *args: Any, **kwargs: Any) -> bool:
        return _entries.entry_exists(_require_text(kwargs.get("name"), "name"))

    def _create_launcher(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        name = _require_text(kwargs.get("name"), "name")
        command = _require_text(kwargs.get("command"), "command")
        path = _entries.create_launcher(name, command)
        return {"path": str(path)}

    def _remove_launcher(self, *args: Any, **kwargs: Any) -> bool:
        return _entries.remove_launcher(_require_text(kwargs.get("name"), "name"))

    def _launcher_name(self, *args: Any, **kwargs: Any) -> str:
        return _entries.launcher_name(_require_text(kwargs.get("name"), "name"))

    def _launcher_path(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return {"path": str(_entries.launcher_path(_require_text(kwargs.get("name"), "name")))}