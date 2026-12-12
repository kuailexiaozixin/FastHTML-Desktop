"""0.2.107/0.2.108 — window.getState's complete field set, pinned.

The state read gained `maximized` (0.2.107) and `focused` (0.2.108) as the
readable duals of the persisted/observable window flags. This module keeps a
single EXACT key-set assertion (no silent additions) plus the per-field
dual tests. Each test is a mutation check: revert the change and this
file goes red.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="SK"\nslug="skt"\nversion="1.0.0"\n'
        'identifier="com.x.skt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def _screen(x, y, w, h, scale=None):
    scr = SimpleNamespace(x=x, y=y, width=w, height=h)
    if scale is not None:
        scr.scale = scale
    return scr


def _install_fake_webview(monkeypatch, screens):
    import sys as _sys
    import types as _types
    fake = _types.SimpleNamespace(screens=screens)
    monkeypatch.setitem(_sys.modules, "webview", fake)
    return fake


class _FakeWindow:
    def __init__(self):
        self.width, self.height = 800, 600
        self.x, self.y = 10, 20
        self.on_top = False
        self.fullscreen = False
        self.focused = False

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen


@pytest.fixture
def app(settings, monkeypatch):
    a = Application(settings)
    a.window = _FakeWindow()
    _install_fake_webview(monkeypatch, [_screen(0, 0, 16384, 16384)])
    return a


def _call(a, method, params=None):
    return a.bridge.call(method, params)


# --- getState maximized dual (0.2.107) -------------------------------------------------

def test_get_state_reports_maximized(app):
    """The persisted maximized flag (window_state since 0.2.42) is now observable."""
    assert _call(app, "window.getState")["data"]["maximized"] is False
    app.window.maximized = True
    assert _call(app, "window.getState")["data"]["maximized"] is True


def test_get_state_maximized_default_is_false_without_attribute(app, monkeypatch):
    """A window handle lacking the maximized attribute reports False, not an error.
    (The fixture's _FakeWindow has no such attribute by default.)"""
    assert not hasattr(app.window, "maximized")
    state = _call(app, "window.getState")["data"]
    assert state["maximized"] is False, state


# --- getState focused dual (0.2.108) ------------------------------------------------------

def test_get_state_reports_focused(app):
    """The live focused flag is the readable dual of the persisted maximized one."""
    assert _call(app, "window.getState")["data"]["focused"] is False
    app.window.focused = True
    assert _call(app, "window.getState")["data"]["focused"] is True


def test_get_state_focused_default_is_false_without_attribute(app):
    """A handle without the attribute reports False (the _FakeWindow's focused
    is stripped for this test to exercise the getattr fallback)."""
    del app.window.focused
    assert not hasattr(app.window, "focused")
    assert _call(app, "window.getState")["data"]["focused"] is False


def test_get_state_full_key_set_is_exact(app, monkeypatch):
    """Every state field is documented and pinned (no silent additions)."""
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1920, 1080)])
    state = _call(app, "window.getState")["data"]
    assert set(state) == {"x", "y", "width", "height", "onTop", "fullscreen",
                          "maximized", "focused", "monitor"}, set(state)
