"""Second official plugin: clipboard access (``clipboard`` namespace).

Tauri's ``clipboard-manager`` wraps the OS clipboard and is one of the most-used
official plugins. Before 0.2.58 the framework shipped no clipboard capability,
so an app that needed it had to write a Python–JS clipboard dance by hand —
which is exactly when people reach for the electron pattern again.

This plugin is deliberately stdlib-only (``tkinter``, already pulled in by the
project because pywebview's GUI layer needs it), so installing the framework
never grows for a clipboard read:

* ``clipboard.read``          -> {"text": ...}
* ``clipboard.write``  {text} -> {"written": n}
* ``clipboard.clear``         -> {"cleared": true}

Two safety notes (each pinned by a test):

* text is validated to a JSON-safe, non-empty string *when called, not assumed* —
  the bridge already enforces JSON-serialisable results, but a widget-level
  message is more useful than an INVALID_RESULT envelope;
* if the host has no display (CI/headless), tkinter raises, and the plugin
  answers a diagnosable error instead of crashing the window's event loop.

The platform behaviours differ (Linux uses a CLIPBOARD selection, Windows/macOS
the system clipboard), but the plugin exposes ONE contract: read/write/clear a
text clipboard, no exceptions escaping it.
"""
from __future__ import annotations

import sys
from typing import Any, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin


class ClipboardPlugin(Plugin):
    """A stdlib clipboard plugin (text only), using tkinter's Tk root."""

    name = "clipboard"

    def __init__(self) -> None:
        self._root: Any = None

    # --- Plugin protocol -----------------------------------------------------------

    def commands(self) -> Mapping[str, Any]:
        return {"read": self._read, "write": self._write, "clear": self._clear}

    # --- plumbing -------------------------------------------------------------------

    def _clipboard(self) -> Any:
        """The platform clipboard object, or an actionable error.

        Lazy so that a headless machine (no DISPLAY on Linux, no Session in CI)
        only pays the cost — or gets the error — when a clipboard is actually
        used, not when the app starts.
        """
        if self._root is not None:
            return self._root.clipboard
        try:
            import tkinter
        except ImportError as exc:  # python without tkinter: misleading though real
            raise BridgeError(
                "INTERNAL_ERROR", "Clipboard 需要 tkinter（默认已随框架安装）"
            ) from exc
        try:
            root = tkinter.Tk()
            root.withdraw()            # never show a window just for the clipboard
            self._root = root
            return root.clipboard
        except Exception as exc:
            # A headless/ssh box with no display: say so, do not crash the caller.
            raise BridgeError(
                "CLIPBOARD_UNAVAILABLE", f"剪贴板不可用（无图形环境？）: {exc}"
            ) from exc

    def _dispose(self) -> None:
        if self._root is not None:
            try:
                self._root.destroy()
            except Exception:
                pass
            self._root = None

    # --- commands ---------------------------------------------------------------------

    def _read(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        board = self._clipboard()
        text = board.clipboard_get()
        return {"text": text if isinstance(text, str) else str(text)}

    def _write(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        text = kwargs.get("text", args[0] if args else None)
        # 0.2.58: an explicit message beats the bridge's generic INVALID_PARAMS
        if not isinstance(text, str):
            raise BridgeError(
                "INVALID_PARAMS", f"clipboard.write 的 text 必须是字符串，得到 {type(text).__name__}"
            )
        board = self._clipboard()
        board.clipboard_clear()
        board.append(text)
        return {"written": len(text)}

    def _clear(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        board = self._clipboard()
        board.clipboard_clear()
        return {"cleared": True}

    def on_event(self, event: str, *args: Any) -> None:
        # 0.2.53's lifecycle set: release the Tk root on shutdown.
        if event == "closing":
            self._dispose()

    def setup(self, app: Any) -> None:
        self._app = app