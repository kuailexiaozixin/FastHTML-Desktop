"""Lifecycle event dispatch to plugins (0.2.46 god-object split, G05).

Extracted from ``Application`` in 0.2.46. Before this, the
"forward an event to every plugin, never raise into the GUI loop" logic
was a private method on the application class. Tauri's event bus is a
standalone piece; this module is its equivalent.

The module-level ``dispatch()`` function owns the no-raise contract: a
failing plugin in ``shown`` / ``closing`` (which run inside pywebview's
event dispatch) must never crash the window (the 0.2.30 lesson).
"""
from __future__ import annotations

import logging
from typing import Any, Sequence

LOGGER = logging.getLogger(__name__)

# The three events the framework currently emits. Kept here so a future
# addition of a fourth event is one line, not a search of the codebase.
LIFECYCLE_EVENTS: tuple[str, ...] = ("startup", "shown", "closing")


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