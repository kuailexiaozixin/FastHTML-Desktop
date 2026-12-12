"""Core API as first-party plugins (0.2.61 — "Everything is a plugin").

The standing rule is now that EVERY capability is a plugin, including the
framework's own. Before 0.2.61 the core surface was registered by
``Application._register_core_api`` — a hardcoded dict that the collision guard
in 0.2.43 deliberately protected from third-party overwrite, which meant the
framework's own four groups were *built in* rather than *pluggable*.

This module turns them into ordinary plugins:

* :class:`SystemPlugin`            — ``system.*``
* :class:`WindowPlugin`            — ``window.*``
* :class:`StoragePlugin`           — ``storage.*``
* :class:`ApplicationUpdatePlugin` — ``applicationUpdate`` (the name is
  deliberately a third-party-legal shape: the plugin-name rule allows an
  uppercase letter after the lowercase first letter, because this capability
  group has been camelCase since 0.2.41.)

Because they are ordinary plugins:

* ``app.plugins`` now lists them alongside third-party ones, so "what this app
  can do" reads in one place;
* a user's plugin may still NOT squat one of their namespaces (0.2.43's guard
  stays: two providers of one namespace is ambiguous, and the built-in one is
  not silently replaced);
* they can be *removed* — ``Application(..., plugins=[])`` registers none of
  them, so an app opens with only its own ``@api_method`` methods, and the
  gate ``core_api=[]`` still hides everything.

The handler implementations are unchanged: this is a pure relocation of the
registration into the plugin protocol, not a behaviour change.
"""
from __future__ import annotations

from typing import Any, Mapping

from ..plugin import Plugin


class _CoreApiPlugin(Plugin):
    """Base for the four core plugins: one namespace, N commands."""

    #: The fully-qualified command names this plugin provides, in a stable
    #: order (overridden by subclasses; the registration path is order-stable
    #: so tests and error messages repeat identically).
    _COMMANDS: tuple[tuple[str, Any], ...] = ()

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        # Bare names only — the plugin prefix supplies the namespace
        # (collect_commands' dotted-name guard stays for third parties).
        return {bare: handler for bare, handler in self._COMMANDS}


class SystemPlugin(_CoreApiPlugin):
    name = "system"


class WindowPlugin(_CoreApiPlugin):
    name = "window"


class StoragePlugin(_CoreApiPlugin):
    name = "storage"


class ApplicationUpdatePlugin(_CoreApiPlugin):
    name = "applicationUpdate"


#: The four core plugins in the order they register (stable for tests/docs).
CORE_PLUGIN_TYPES: tuple[type[_CoreApiPlugin], ...] = (
    SystemPlugin, WindowPlugin, StoragePlugin, ApplicationUpdatePlugin,
)

#: Their namespaces, as a set, for the 0.2.43 collision guard.
CORE_PLUGIN_GROUPS: frozenset[str] = frozenset(t.name for t in CORE_PLUGIN_TYPES)