"""Window-geometry persistence, Tauri `window-state` parity.

Extracted from ``Application`` in 0.2.45 as part of the god-object split
(G05 in docs/TAURI-BENCHMARK.md): the 0.2.42 save/restore logic lived inside
the 400-line ``application.py``; it now has its own module, testable without
constructing an ``Application``.

``WindowStateManager`` owns:
  * the storage key (``__forge_window_state``),
  * reading + sanitising a persisted geometry (bounds check against the
    current screen, reject corrupt / off-screen / 0-size payloads),
  * writing the live geometry on close,
  * the ``_save``/``_restore`` pair called by ``Application``.

The manager is constructed with a ``JsonStorage`` instance, so all the
atomic-write guarantees that storage already has are inherited for free.

0.2.89: per-label persistence for multi-window apps (Tauri's window-state
plugin keeps one state per window label). The PRIMARY window keeps the
historical ``__forge_window_state`` key byte-for-byte; every other label
uses ``__forge_window_state:<label>``, so existing single-window apps see no
change and secondary windows persist independently.
"""
from __future__ import annotations

import logging
from typing import Any, Mapping, Optional

from .storage.json_store import JsonStorage
from .windows import PRIMARY_LABEL

LOGGER = logging.getLogger(__name__)

#: The storage key under which the window geometry is persisted.
#: Exported (not a bare module-level private) so ``Application`` and tests
#: can reference it without re-implementing the string.
WINDOW_STATE_KEY = "__forge_window_state"

#: Guard rails for a restored state. A value outside these bounds means the
#: payload is corrupt or comes from a different machine — fall back to
#: defaults rather than opening a zero-size or absurd window.
_WINDOW_MIN_SIDE = 120
_WINDOW_MAX_SIDE = 16384


def clamp_size(width: int, height: int, screen_w: int, screen_h: int) -> tuple[int, int]:
    """Clamp a size to a screen (0.2.100), the ONE clamp rule of the framework.

    Both restore-on-open and ``window.setSize`` (via the service) fit the
    window inside its host screen with the same formula — a size clamped
    here is a size restore re-accepts unchanged (idempotent). The minimum
    side wins over a tiny screen: a 100px-wide virtual display still gets
    a 120px window rather than an unusable one.
    """
    return (min(width, max(_WINDOW_MIN_SIDE, screen_w)),
            min(height, max(_WINDOW_MIN_SIDE, screen_h)))


class WindowStateManager:
    """Persist and restore the live window's geometry (width/height/x/y/maximized).

    Usage::

        manager = WindowStateManager(storage)
        # on open:
        manager.restore(screen, window_kw)   # overlays saved state on the kwargs
        # on close:
        manager.save(window)                 # reads live geometry into storage

    Every public method is exception-safe for the GUI-thread case: a failure
    to read/write the store never raises — the window must still open/close
    normally. A corrupted or off-screen state silently falls back to the
    defaults, never producing a zero-size window.
    """

    def __init__(self, storage: JsonStorage, label: str = PRIMARY_LABEL) -> None:
        self._storage = storage
        # 0.2.89: one storage key per window label. The primary keeps the
        # historical bare key; others are namespaced by label.
        self.label = (label or PRIMARY_LABEL).strip() or PRIMARY_LABEL
        self.key = (WINDOW_STATE_KEY if self.label == PRIMARY_LABEL
                    else f"{WINDOW_STATE_KEY}:{self.label}")

    # --- reading -------------------------------------------------------------

    def read(self) -> Optional[dict[str, Any]]:
        """Return the persisted geometry, or None when absent/unusable.

        The payload must be a dict with:
          - ``width`` / ``height``: int, in ``[_WINDOW_MIN_SIDE, _WINDOW_MAX_SIDE]``;
          - optional ``x`` / ``y``: int;
          - optional ``maximized``: bool.
        Any other shape (non-dict, non-int side, out-of-range side, wrong
        nesting) is treated as unusable and yields ``None``.
        """
        try:
            raw = self._storage.get(self.key)
        except Exception:
            return None
        if not isinstance(raw, dict):
            return None
        out: dict[str, Any] = {}
        for field in ("width", "height"):
            value = raw.get(field)
            if isinstance(value, bool) or not isinstance(value, int):
                return None
            if not (_WINDOW_MIN_SIDE <= value <= _WINDOW_MAX_SIDE):
                return None
            out[field] = value
        for field in ("x", "y"):
            value = raw.get(field)
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, int):
                return None
            out[field] = value
        out["maximized"] = bool(raw.get("maximized", False))
        return out

    # --- restore -------------------------------------------------------------

    def restore(self, screen: Any, window_kw: dict[str, Any]) -> None:
        """Overlay a saved geometry onto *window_kw*, clamped to *screen*.

        A saved position that lands (partly) off-screen — a monitor was
        unplugged, or the resolution shrank — is discarded rather than
        opening the window somewhere the user cannot see. This mirrors Tauri.

        Returns without mutating *window_kw* when no saved state is present,
        the screen has no usable size, or the payload is unusable.
        """
        state = self.read()
        if not state:
            return
        try:
            screen_w = int(getattr(screen, "width"))
            screen_h = int(getattr(screen, "height"))
        except (TypeError, ValueError):
            return
        if screen_w <= 0 or screen_h <= 0:
            return
        width, height = clamp_size(state["width"], state["height"], screen_w, screen_h)
        window_kw["width"] = width
        window_kw["height"] = height
        if "x" in state and "y" in state:
            # Keep the window REACHABLE: its left/top corner must sit inside
            # the screen (allowing a little negative for the off-screen taskbar),
            # and at least _WINDOW_MIN_SIDE of it must remain visible. The body
            # MAY cross the right/bottom edge — Tauri keeps such states; only a
            # fully invisible position is discarded.
            if 0 <= state["x"] <= max(screen_w - _WINDOW_MIN_SIDE, 0) \
                    and 0 <= state["y"] <= max(screen_h - _WINDOW_MIN_SIDE, 0):
                window_kw["x"] = state["x"]
                window_kw["y"] = state["y"]
        if state["maximized"]:
            window_kw["maximized"] = True
            window_kw["fullscreen"] = False   # maximized and fullscreen conflict

    # --- save ----------------------------------------------------------------

    def save(self, window: Any) -> None:
        """Persist the live geometry of *window*. Never raises.

        *window* may be ``None`` (window not yet created or already destroyed),
        and its geometry getters may themselves raise (the backend no longer
        reports it). All three cases are swallowed: a failed save must never
        block closing the window.
        """
        self.save_now(window)

    def save_now(self, window: Any) -> bool:
        """Persist *window*'s geometry NOW; return whether it landed (0.2.92).

        The reportable twin of :meth:`save` (which stays fire-and-forget for
        the closing path). Same never-raises contract, but the caller learns
        the outcome — the geometry writers (``window.setSize`` /
        ``setPosition``) use it for write-through persistence, so a crash
        between a resize and the eventual close no longer loses the geometry.
        A ``None`` window is ``False`` (nothing to persist), a raising getter
        or a failing store is ``False`` (logged at debug, as before).
        """
        if window is None:
            return False
        try:
            state = {
                "width": int(window.width),
                "height": int(window.height),
                "x": int(window.x),
                "y": int(window.y),
                "maximized": bool(getattr(window, "maximized", False)),
            }
            self._storage.set(self.key, state)
            return True
        except Exception:
            LOGGER.debug("FastHTML-Desktop 窗口状态保存失败", exc_info=True)
            return False


def create_manager(storage: JsonStorage, label: str = PRIMARY_LABEL) -> WindowStateManager:
    """Factory (used by Application; also handy in tests)."""
    return WindowStateManager(storage, label=label)