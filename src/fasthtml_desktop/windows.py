"""Multi-window registry (Tauri parity, G04).

Before 0.2.49 the framework was strictly single-window: ``Application.window``
was one slot, ``SystemService`` resolved "the window" through a provider lambda
pointing at that slot, and ``Bridge`` had a single ``_window`` for event
dispatch. Tauri is multi-window by design — ``WebviewWindowBuilder`` spawns
additional windows, each addressable by label.

0.2.49 adds the registry that makes extra windows possible WITHOUT breaking
the single-window contract:

* ``Application.window`` remains the **primary** window (an alias), so every
  existing app keeps working byte-for-byte;
* every window gets a label; ``window.*`` RPC methods accept an optional
  ``window`` label and default to the primary;
* ``Bridge.emit`` gains the same optional label so an event can be routed to
  a specific window while ``emit(event, data)`` still fans out to the primary
  (today's behaviour);
* closing a non-primary window removes it from the registry; closing the
  primary keeps it registered (the app is shutting down).

The registry owns no pywebview types — it stores opaque handles, so it is
testable without booting a GUI.
"""
from __future__ import annotations

import threading
from typing import Any, Iterator, Optional

#: The label of the window that ``app.window`` resolves to. Kept as a
#: constant (not magic) so tests and the API layer agree on it.
PRIMARY_LABEL = "main"


class WindowRegistry:
    """A thread-safe label → window-handle registry.

    Handles are opaque (pywebview window objects); the registry never
    inspects them, which keeps it testable in a plain unit test.
    """

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._windows: dict[str, Any] = {}
        self._primary: Optional[str] = None

    # --- registration ---------------------------------------------------------

    def add(self, window: Any, *, label: str = "", primary: bool = False) -> str:
        """Register *window* under *label* and return the label used.

        * an empty label is auto-minted (``w1``, ``w2``, …);
        * a duplicate label is refused (two windows cannot share one address);
        * the FIRST window added is the primary unless told otherwise;
        * adding a second ``primary=True`` DEMOTES nothing explicitly — it
          replaces the primary pointer, so the app has exactly one.
        """
        if not label:
            label = self._mint_label()
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"窗口 label 必须是非空字符串，得到 {label!r}")
        label = label.strip()
        with self._lock:
            if label in self._windows:
                raise ValueError(f"窗口 label 已存在: {label!r}")
            self._windows[label] = window
            if primary or self._primary is None:
                self._primary = label
        return label

    def _mint_label(self) -> str:
        with self._lock:
            index = 1
            while f"w{index}" in self._windows:
                index += 1
            return f"w{index}"

    # --- lookup ----------------------------------------------------------------

    def get(self, label: str) -> Optional[Any]:
        with self._lock:
            return self._windows.get(label)

    @property
    def primary(self) -> Optional[Any]:
        """The window ``Application.window`` resolves to (or None)."""
        with self._lock:
            label = self._primary
            return None if label is None else self._windows.get(label)

    @property
    def primary_label(self) -> Optional[str]:
        with self._lock:
            return self._primary

    def labels(self) -> list[str]:
        with self._lock:
            return list(self._windows)

    def __len__(self) -> int:
        with self._lock:
            return len(self._windows)

    def __iter__(self) -> Iterator[tuple[str, Any]]:
        with self._lock:
            return iter(list(self._windows.items()))

    def __contains__(self, label: object) -> bool:
        with self._lock:
            return label in self._windows

    # --- resolution ------------------------------------------------------------

    def resolve(self, label: Optional[str] = None) -> Optional[Any]:
        """Return the window for *label*, or the primary when ``None``/empty.

        This is the seam the API layer uses: ``window.minimize`` with no
        argument hits the primary (the single-window behaviour), while
        ``window.minimize(window="w2")`` hits that window.
        """
        if not label:
            return self.primary
        with self._lock:
            return self._windows.get(str(label).strip())

    # --- teardown ---------------------------------------------------------------

    def remove(self, label: str) -> bool:
        """Unregister a window. The primary never leaves while others remain.

        Removing the primary would strand every ``app.window`` reader, so it
        is refused unless it is the ONLY window (i.e. the app is shutting
        down and there is nothing to promote).
        """
        with self._lock:
            if label not in self._windows:
                return False
            if label == self._primary and len(self._windows) > 1:
                return False
            del self._windows[label]
            if label == self._primary:
                self._primary = None
            return True