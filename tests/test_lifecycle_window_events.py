"""0.2.53 — plugin lifecycle events now include the window events (G03 deepening).

Before 0.2.53 the plugin lifecycle event set was the three application events
(``startup`` / ``shown`` / ``closing``). Tauri's plugins also get window
lifecycle events — minimized, maximized, restored, resized — which is how a
tray plugin or a state-persistence plugin reacts to the whole window lifecycle.

0.2.53 adds those four events to the same no-raise dispatch path and forwards
the window's registry LABEL (0.2.49) so a plugin can tell WHICH window changed.
``attach_window_events(window, sink)`` wires pywebview's window events and
skips any the backend does not expose.

Each test is a mutation check: revert the 0.2.53 fix in lifecycle.py and this
file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Plugin
from fasthtml_desktop.lifecycle import (
    LIFECYCLE_EVENTS,
    attach_window_events,
    dispatch,
)


class _FakeWindow:
    """A minimal window with an events bus that records the callbacks."""
    def __init__(self, label="w"):
        self._label = label
        self.events = _Events()


class _Events:
    """A pywebview-style event list: `+=` appends, and firing calls them."""
    def __init__(self, present=()):
        self._callbacks: list = []
        self._present = set(present)

    def __iadd__(self, callback):
        self._callbacks.append(callback)
        return self

    def fire(self):
        for cb in list(self._callbacks):
            cb()

    # Only the "present" events exist as attributes; the rest are absent, the
    # way a GTK backend without `resized` behaves.
    def __getattr__(self, name):
        if name in self._present:
            return self
        raise AttributeError(name)


# --- the event set is complete -------------------------------------------------

def test_event_set_includes_both_families():
    assert "startup" in LIFECYCLE_EVENTS
    assert "shown" in LIFECYCLE_EVENTS
    assert "closing" in LIFECYCLE_EVENTS
    for event in ("minimized", "maximized", "restored", "resized"):
        assert event in LIFECYCLE_EVENTS, event


def test_event_set_is_ordered_app_first():
    """The three application events stay first; the four window events follow."""
    assert LIFECYCLE_EVENTS[:3] == ("startup", "shown", "closing")
    assert set(LIFECYCLE_EVENTS[3:]) == {"minimized", "maximized", "restored", "resized"}


# --- attach_window_events --------------------------------------------------------

def test_attach_skips_events_the_backend_lacks():
    """A backend exposing only `minimized` wires only `minimized`.

    This is the GTK-without-`resized` case: ``getattr(window.events, name,
    None)`` must skip the missing attribute rather than raise, and the events
    the backend DOES expose must still be wired.
    """
    class _List:
        def __init__(self):
            self._cbs = []
        def __iadd__(self, cb):
            self._cbs.append(cb); return self
        def fire(self):
            for cb in list(self._cbs):
                cb()

    class _PartialEvents:
        """Only `minimized` exists — the others are absent (AttributeError)."""
        def __init__(self):
            self.minimized = _List()

    class _Win:
        def __init__(self):
            self._label = "palette"
            self.events = _PartialEvents()

    win = _Win()
    seen = []
    attach_window_events(win, lambda event, label: seen.append((event, label)),
                         label="palette")
    win.events.minimized.fire()
    assert seen == [("minimized", "palette")], seen


def test_attach_forwards_the_event_name_and_label():
    class _Win:
        def __init__(self):
            self._label = "palette"
            class _E:
                minimized = None  # type: ignore[assignment]
            self.events = _E()

    # Build an events object where each supported event is its own list.
    class _List:
        def __init__(self):
            self._cbs = []
        def __iadd__(self, cb):
            self._cbs.append(cb); return self
        def fire(self):
            for cb in list(self._cbs):
                cb()

    class _Win2:
        def __init__(self, label):
            self._label = label
            self.events = type("E", (), {})()
            for name in ("minimized", "maximized", "restored", "resized"):
                setattr(self.events, name, _List())

    win = _Win2("palette")
    seen = []
    attach_window_events(win, lambda event, label: seen.append((event, label)),
                         label="palette")
    for name in ("minimized", "maximized", "restored", "resized"):
        getattr(win.events, name).fire()
    assert seen == [
        ("minimized", "palette"), ("maximized", "palette"),
        ("restored", "palette"), ("resized", "palette"),
    ], seen


def test_dispatch_still_carries_the_label(events=None):
    seen = []

    class _P(Plugin):
        name = "echo"
        def on_event(self, event, *args):
            seen.append((event, args))

    dispatch([_P()], "minimized", "palette")
    assert seen == [("minimized", ("palette",))], seen


def test_failing_plugin_does_not_crash_a_window_event():
    class _Boom(Plugin):
        name = "boom"
        def on_event(self, event, *args):
            raise RuntimeError("plugin bug")

    seen = []

    class _Ok(Plugin):
        name = "ok"
        def on_event(self, event, *args):
            seen.append(event)

    dispatch([_Boom(), _Ok()], "resized", "palette")   # must not raise
    assert seen == ["resized"], seen


# --- the sink signature the application relies on --------------------------------

def test_emit_window_lifecycle_signature_is_stable():
    import inspect
    from fasthtml_desktop.application import Application

    sig = inspect.signature(Application._emit_window_lifecycle)
    assert list(sig.parameters) == ["self", "event", "label"], list(sig.parameters)


def test_attach_window_events_signature_is_stable():
    import inspect
    # (window, sink, label="") — the label is an explicit parameter because the
    # window HANDLE carries no registry label of its own.
    assert list(inspect.signature(attach_window_events).parameters) == ["window", "sink", "label"]