"""Per-window capability gating (0.2.52 deepening; Tauri per-window capabilities).

0.2.41/0.2.44 made the capability gate global: one set of groups for the whole
app. Tauri's capability files are **per-window** — a secondary window rendering
untrusted content gets a narrower grant than the main window even though both
share one binary.

0.2.52 adds the per-window layer:

* ``CapabilityRegistry`` maps a **window label** to the set of allowed groups.
* ``Bridge.resolve_capability(label)`` returns the effective set for a label:
  the **union of the global set and the per-window set** is NOT taken — a
  per-window entry REPLACES the global one for that label, which is the only
  way to *narrow* a grant. A label with no entry inherits the global set
  (backward compatible: every existing app is single-window and unaffected).
* ``core_api=`` / ``[capabilities]`` still define the GLOBAL set; the registry
  only ever tightens it.

The bridge uses it when calling a core method: a gated-out method returns
``METHOD_NOT_FOUND`` (the 0.2.41 contract), so a narrowed window simply cannot
see the capability at all.
"""
from __future__ import annotations

import threading
from typing import Any, Iterable, Optional


class CapabilityRegistry:
    """A thread-safe label → allowed-group-set registry (0.2.52).

    The registry only stores sets of group names (strings); resolution needs
    no imports, so it is trivially testable and safe to consult on the RPC
    hot path.
    """

    def __init__(self, global_set: Optional[frozenset[str]] = None) -> None:
        self._global: frozenset[str] | None = (
            None if global_set is None else frozenset(global_set)
        )
        self._lock = threading.RLock()
        self._per_window: dict[str, frozenset[str]] = {}

    @property
    def global_set(self) -> Optional[frozenset[str]]:
        """The app-wide set (``None`` = unrestricted, the default)."""
        return self._global

    def set_global(self, groups: Optional[Iterable[str]]) -> None:
        """Replace the app-wide set. ``None`` restores "unrestricted"."""
        self._global = None if groups is None else frozenset(groups)

    # --- per-window ---------------------------------------------------------------

    def register(self, label: str, groups: Iterable[str]) -> None:
        """Grant *groups* to the window *label*.

        A blank label is refused: it reads as "the global" in every lookup
        path (0.2.31's unknown-key discipline, applied to a value).
        """
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"能力 label 必须是非空字符串，得到 {label!r}")
        with self._lock:
            self._per_window[label.strip()] = frozenset(groups)

    def unregister(self, label: str) -> bool:
        with self._lock:
            return self._per_window.pop(str(label).strip(), None) is not None

    def labels(self) -> list[str]:
        with self._lock:
            return list(self._per_window)

    def __len__(self) -> int:
        with self._lock:
            return len(self._per_window)

    def __contains__(self, label: object) -> bool:
        with self._lock:
            return label in self._per_window

    # --- resolution -----------------------------------------------------------------

    def resolve(self, label: Optional[str] = None) -> Optional[set[str]]:
        """The effective set for *label*.

        * a label with an entry gets THAT entry — a per-window grant REPLACES
          the global one, which is the only way to narrow it;
        * a label without one inherits the global set (backward compatible);
        * when the global set is ``None`` (unrestricted) and no entry exists,
          the answer is ``None`` = unrestricted.
        """
        if not label:
            return None if self._global is None else set(self._global)
        with self._lock:
            entry = self._per_window.get(str(label).strip())
            if entry is not None:
                return set(entry)
        return None if self._global is None else set(self._global)

    def allows(self, method: str, label: Optional[str] = None) -> bool:
        """Whether *method* (a dotted name) is allowed for *label*.

        Unrestricted (``None``) always allows. Otherwise the method's group
        (its dotted prefix) must be in the effective set.
        """
        effective = self.resolve(label)
        if effective is None:
            return True
        return method.split(".", 1)[0] in effective