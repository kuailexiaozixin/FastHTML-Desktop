"""Eleventh official plugin: file dialogs (``dialog`` namespace).

Before 0.2.78 the three file dialogs (open / save / pick-directory) lived ONLY
inside the core ``system`` group (``system.openFileDialog`` etc.) — there was
no way to grant an app exactly the dialog capability without the rest of
``system``, and no ``dialog.*`` face at all. Tauri ships ``dialog`` as its own
plugin for this reason.

This plugin gives the dialog surface its OWN capability group while keeping
ONE implementation (``SystemService`` methods — the plugin delegates, it does
not re-implement):

    dialog.capability                       -> {"available", "backend"}
    dialog.openFile {fileTypes?, directory?, multiple?} -> [paths]
    dialog.saveFile {filename?, fileTypes?, directory?} -> path
    dialog.selectDirectory {directory?}   -> path

Boundary with core ``system`` (drawn deliberately):

* ``system`` keeps app-info / openPath / window controls AND its historical
  dialog aliases (``system.openFileDialog`` …) — existing apps are untouched
  (the 0.2.61 byte-compatibility discipline);
* ``dialog`` is the grantable face: ``core_api=["dialog"]`` enables dialogs
  WITHOUT the rest of system — the least-privilege shape Tauri's plugin
  model exists to provide.

``capability`` honestly reports whether a window exists to host a native
dialog (pywebview needs one); the service methods themselves raise a clear
error when they are called without one.
"""
from __future__ import annotations

from typing import Any, Mapping

from ..plugin import Plugin


class DialogPlugin(Plugin):
    """The file-dialog surface as its own capability group."""

    name = "dialog"

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        if getattr(self, "_app", None) is None:
            raise RuntimeError("dialog 插件尚未 setup（未挂载到 Application）")
        service = self._app.system
        return {
            "capability": self._capability,
            "openFile": service.open_file_dialog,
            "saveFile": service.save_file_dialog,
            "selectDirectory": service.select_directory,
        }

    def _capability(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        window = getattr(self._app, "window", None) if self._app is not None else None
        return {"available": window is not None, "backend": "pywebview" if window is not None else ""}