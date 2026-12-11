"""Lifecycle event dispatch to plugins (0.2.46 god-object split, G05).

Extracted from ``Application`` in 0.2.46. Before this, the
"forward an event to every plugin, never raise into the GUI loop" logic
was a private method on the application class. Tauri's event bus is a
standalone piece; this module is its equivalent.

The module-level ``dispatch()`` function owns the no-raise contract: a
failing plugin in ``shown`` / ``closing`` (which run inside pywebview's
event dispatch) must never crash the window (the 0.2.30 lesson).

0.2.53 adds the WINDOW lifecycle events Tauri plugins get — ``minimized``,
``maximized``, ``restored``, ``resized`` — alongside the three application
lifecycle events. They are dispatched from the same no-raise path, and a
window argument (the 0.2.49 registry label) is forwarded so a plugin can tell
WHICH window changed.
"""
from __future__ import annotations

import logging
from typing import Any, Sequence

LOGGER = logging.getLogger(__name__)

# Application lifecycle events (the original three).
_APP_EVENTS: tuple[str, ...] = ("startup", "shown", "closing")

# Window lifecycle events (0.2.53 — pywebview's window events, forwarded to
# plugins so they can react to the whole window lifecycle, as Tauri's plugins
# do). `closing` and `shown` are already covered above.
_WINDOW_EVENTS: tuple[str, ...] = ("minimized", "maximized", "restored", "resized")

#: Every event the framework dispatches, kept here so a future addition is one
#: line, not a search of the codebase.
LIFECYCLE_EVENTS: tuple[str, ...] = _APP_EVENTS + _WINDOW_EVENTS


def dispatch(plugins: Sequence[Any], event: str, *args: Any) -> None:
    """Forward *event* to every plugin's ``on_event``. Never raises.

    A plugin exception is logged (with the plugin name and the event) and
    swallowed: closing must always succeed, and a post-setup nit in one
    plugin must not make the app unlaunchable.
    """
    for plugin in plugins:
        try:
            plugin.on_event(event, *args)
        except Exception:
            LOGGER.exception(
                "插件 %r 在 %s 事件中失败（已忽略）",
                getattr(plugin, "name", plugin), event,
            )


def attach_window_events(window: Any, sink: Any, label: str = "") -> None:
    """Wire pywebview's window events to *sink(event, label)*.

    0.2.53: pywebview's event dispatch is a callback list, so this attaches one
    callback per event that forwards ``event`` plus *label*. Events the backend
    does not expose are skipped (``getattr`` returns nothing), which is how a
    Linux GTK backend without ``resized`` is handled.

    The window HANDLE does not carry its registry label, so the caller passes it
    explicitly (from ``Application._windows``, which is the only thing that knows
    the mapping). Defaults to the primary label shape.
    """
    for event in _WINDOW_EVENTS:
        dispatcher = getattr(window.events, event, None)
        if dispatcher is None:
            continue  # the backend does not expose this event
        dispatcher += (lambda *_, _event=event: sink(_event, label))