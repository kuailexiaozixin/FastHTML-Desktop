"""0.2.20 — install_focus_poll's on_change must fire only on a genuine change.

Before 0.2.20, install_focus_poll's handler fired on_change when
`new_id is not None and new_id != state["build_id"]`. With the default
`initial_build_id=None` — which is exactly how application.py calls it — the
first successful focus fetch RECORDS the id while check_and_reload (correctly)
does not reload it (it has no previous id to compare). The handler, however,
fired on_change for that first capture: a caller told "the build changed"
when nothing changed, and a caller that reloads or notifies on it acts on a
non-event.

0.2.20 keeps the recorded id advancing (so the next focus compares correctly)
but fires on_change only when a previous id existed and differs — matching
check_and_reload's own `last_build_id is not None` guard.

Each test is a mutation check: revert the 0.2.20 fix in
desktop/runtime_bridge.py and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.desktop import runtime_bridge


class _Event:
    """A pywebview-style event supporting += (pywebview's event object)."""
    def __init__(self):
        self._handlers = []

    def __iadd__(self, handler):
        self._handlers.append(handler)
        return self

    def fire(self):
        for h in list(self._handlers):
            h()


class _Events:
    def __init__(self):
        self.focused = _Event()


class _FakeWindow:
    def __init__(self):
        self.events = _Events()
        self.reloads: list[str] = []

    def evaluate_js(self, script):
        self.reloads.append(script)


@pytest.fixture
def wired(monkeypatch):
    """Install a focus poll with a controllable build-id probe."""
    window = _FakeWindow()
    fired: list[str] = []
    probe = {"ids": iter([])}

    def _fake_fetch(url, *, timeout=2.0):
        try:
            return next(probe["ids"])
        except StopIteration:
            return None

    monkeypatch.setattr(runtime_bridge, "fetch_build_id", _fake_fetch)
    assert runtime_bridge.install_focus_poll(
        window, "http://127.0.0.1:1/__forge/version",
        on_change=lambda nid: fired.append(nid),
    ) is True
    return window, probe, fired


def test_first_capture_does_not_fire_on_change(wired):
    """The first focus only RECORDS the id — no on_change (the 0.2.20 core case)."""
    window, probe, fired = wired
    probe["ids"] = iter(["abc"])
    window.events.focused.fire()
    assert fired == [], f"first capture must not fire on_change, got {fired}"
    # It must not reload either (no previous id to compare).
    assert window.reloads == [], window.reloads


def test_real_change_fires_on_change(wired):
    window, probe, fired = wired
    probe["ids"] = iter(["abc", "def"])
    window.events.focused.fire()   # first capture: silent
    window.events.focused.fire()   # abc -> def: a real change
    assert fired == ["def"], fired
    assert window.reloads, "a real change must reload the page"


def test_same_id_does_not_fire(wired):
    window, probe, fired = wired
    probe["ids"] = iter(["abc", "abc", "abc"])
    window.events.focused.fire()
    window.events.focused.fire()
    window.events.focused.fire()
    assert fired == [], fired
    assert window.reloads == [], window.reloads


def test_failed_fetch_is_silent_and_keeps_state(wired):
    """A fetch failure returns the previous id and must not fire on_change."""
    window, probe, fired = wired
    probe["ids"] = iter(["abc", None, "abc"])
    window.events.focused.fire()   # capture abc
    window.events.focused.fire()   # fetch fails -> previous id returned
    window.events.focused.fire()   # same id again
    assert fired == [], fired


def test_change_after_failed_fetch_fires(wired):
    """A failure must not erase the recorded id: a later change still fires."""
    window, probe, fired = wired
    probe["ids"] = iter(["abc", None, "xyz"])
    window.events.focused.fire()
    window.events.focused.fire()
    window.events.focused.fire()
    assert fired == ["xyz"], fired


def test_explicit_initial_build_id_first_focus_silent(wired):
    """With initial_build_id given, the first focus compares against it."""
    window = _FakeWindow()
    fired: list[str] = []
    probe = {"ids": iter([])}
    import fasthtml_desktop.desktop.runtime_bridge as rb

    def _fake_fetch(url, *, timeout=2.0):
        try:
            return next(probe["ids"])
        except StopIteration:
            return None
    original = rb.fetch_build_id
    rb.fetch_build_id = _fake_fetch
    try:
        assert rb.install_focus_poll(
            window, "http://127.0.0.1:1/__forge/version",
            on_change=lambda nid: fired.append(nid), initial_build_id="seed",
        ) is True
        probe["ids"] = iter(["seed"])   # unchanged
        window.events.focused.fire()
        assert fired == [], fired
        probe["ids"] = iter(["next"])  # changed
        window.events.focused.fire()
        assert fired == ["next"], fired
    finally:
        rb.fetch_build_id = original