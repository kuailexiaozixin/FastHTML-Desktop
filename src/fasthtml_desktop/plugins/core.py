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

import threading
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


def _next_delay(current: float, failed: bool, base: float) -> float:
    """The scheduler's next wait after a poll (0.2.88 backoff, pure).

    A failure (exception, or a ``code < 0`` result — the updater reports
    transport/format failures as data, not exceptions) doubles the wait,
    capped at 8x the base interval; any answered check resets to the base.
    Pure so the sequence is unit-testable without sleeping.
    """
    if failed:
        doubled = (current or base) * 2
        return min(doubled, base * 8) if base > 0 else current
    return base


class ApplicationUpdatePlugin(_CoreApiPlugin):
    """The updater group, plus optional scheduled checks (0.2.87).

    When a check interval is configured (constructor ``check_interval_s``
    wins, else ``[applicationUpdate] checkIntervalSeconds``), a daemon thread
    periodically runs ``applicationUpdater.check()`` and emits
    ``applicationUpdate.available`` through the bridge whenever an update is
    found. The ``closing`` lifecycle event stops the thread, and a gated-out
    group never schedules (the same least-privilege rule as its commands).
    With no interval configured (the default), behaviour is exactly the
    pre-0.2.87 manual check.

    0.2.88: failed polls (exception or ``code < 0``) back off exponentially
    (2x per failure, capped at 8x the base interval); any answered check
    resets the cadence to the base interval.

    0.2.96: ``check_on_startup`` (constructor, else
    ``[applicationUpdate] checkOnStartup``) runs the first poll immediately
    instead of waiting one interval — the thread still does the work, so
    Application construction never blocks on the network.
    """

    name = "applicationUpdate"

    def __init__(self, check_interval_s: float | None = None,
                 check_on_startup: bool | None = None) -> None:
        self._check_interval_s = check_interval_s
        self._check_on_startup = check_on_startup
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._interval_s: float = 0.0
        self._startup_check = False

    def setup(self, app: Any) -> None:
        super().setup(app)
        # Respect the capability gate: a gated-out group must not schedule.
        core_api = getattr(app, "_core_api", None)
        if core_api is not None and "applicationUpdate" not in core_api:
            return
        interval: float = 0.0
        if self._check_interval_s is not None:
            interval = float(self._check_interval_s)
        else:
            raw = getattr(getattr(app.settings, "application_update", None),
                          "check_interval_seconds", 0) or 0
            try:
                interval = float(raw)
            except (TypeError, ValueError):
                interval = 0.0
        if interval > 0:
            self._interval_s = interval
            # 0.2.96: startup check (constructor wins, else the setting).
            if self._check_on_startup is not None:
                self._startup_check = bool(self._check_on_startup)
            else:
                self._startup_check = bool(
                    getattr(getattr(app.settings, "application_update", None),
                            "check_on_startup", False))
            self._thread = threading.Thread(
                target=self._schedule_loop, daemon=True,
                name="fasthtml-update-checker")
            self._thread.start()

    def _poll_once(self) -> tuple[bool, Any]:
        """One check attempt; returns (failed, result). Never raises."""
        try:
            result = self._app.application_updater.check()
        except Exception:
            return True, None
        failed = not (isinstance(result, Mapping)
                      and isinstance(result.get("code"), int)
                      and result.get("code", -1) >= 0)
        return failed, result

    def _schedule_loop(self) -> None:
        # 0.2.88: exponential backoff on failure (exception OR code < 0 — the
        # updater reports transport/format failures as code -1 data), capped
        # at 8x the base interval; any answered check resets the cadence.
        # 0.2.96: check_on_startup runs the first poll immediately (no wait).
        delay = self._interval_s
        startup_pending = self._startup_check
        while not self._stop.is_set():
            if startup_pending:
                startup_pending = False
            elif self._stop.wait(delay):
                break
            failed, result = self._poll_once()
            delay = _next_delay(delay, failed, self._interval_s)
            if not failed and isinstance(result, Mapping) and result.get("code") == 0:
                try:
                    self._app.bridge.emit("applicationUpdate.available", dict(result))
                except Exception:
                    pass    # emit failures never kill the scheduler either

    def on_event(self, event: str, *args: Any) -> None:
        if event == "closing":
            self._stop.set()


#: The four core plugins in the order they register (stable for tests/docs).
CORE_PLUGIN_TYPES: tuple[type[_CoreApiPlugin], ...] = (
    SystemPlugin, WindowPlugin, StoragePlugin, ApplicationUpdatePlugin,
)

#: Their namespaces, as a set, for the 0.2.43 collision guard.
CORE_PLUGIN_GROUPS: frozenset[str] = frozenset(t.name for t in CORE_PLUGIN_TYPES)