"""0.2.89 — per-label window-state persistence (multi-window geometry).

Before 0.2.89 there was exactly one persisted geometry (the primary's, under
``__forge_window_state``): secondary windows lost their geometry on every
restart, and Tauri's window-state plugin keeps one state per window label.

This round:
  * WindowStateManager gains a label (primary keeps the historical bare key;
    others use ``__forge_window_state:<label>``);
  * Application caches managers per label (``window_state_manager(label)``),
    restore/save take a label, and ``open_window`` hooks the label's own
    ``closing`` event to persist its geometry.

Each test is a mutation check: revert the 0.2.89 change and this file goes red.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.settings import Settings
from fasthtml_desktop.storage.json_store import JsonStorage
from fasthtml_desktop.window_state import WINDOW_STATE_KEY, WindowStateManager


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="WL"\nslug="wlt"\nversion="1.0.0"\n'
        'identifier="com.x.wlt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    s.app_data_dir.mkdir(parents=True, exist_ok=True)
    return s


def _window(width=1280, height=800, x=100, y=200, maximized=False, with_events=False):
    win = SimpleNamespace(width=width, height=height, x=x, y=y,
                          maximized=maximized)
    if with_events:
        win.events = SimpleNamespace(closing=_Dispatcher())
    return win


class _Dispatcher:
    """Minimal pywebview-style event: supports += and fire()."""
    def __init__(self):
        self._handlers: list = []

    def __iadd__(self, handler):
        self._handlers.append(handler)
        return self

    def fire(self):
        for handler in list(self._handlers):
            handler()


def _screen(width=1920, height=1080):
    return SimpleNamespace(width=width, height=height)


# --- manager keys ----------------------------------------------------------------------

def test_primary_keeps_the_historical_key(settings):
    storage = JsonStorage(settings.app_data_dir / "storage.json")
    storage.initialize()
    manager = WindowStateManager(storage)
    assert manager.key == WINDOW_STATE_KEY == "__forge_window_state"


def test_secondary_label_gets_a_suffixed_key(settings):
    storage = JsonStorage(settings.app_data_dir / "storage.json")
    storage.initialize()
    manager = WindowStateManager(storage, label="aux")
    assert manager.key == "__forge_window_state:aux"
    assert manager.label == "aux"


def test_empty_label_resolves_to_primary(settings):
    storage = JsonStorage(settings.app_data_dir / "storage.json")
    storage.initialize()
    assert WindowStateManager(storage, label="").key == WINDOW_STATE_KEY


# --- independence ------------------------------------------------------------------------

def test_two_labels_persist_independently(settings):
    storage = JsonStorage(settings.app_data_dir / "storage.json")
    storage.initialize()
    main = WindowStateManager(storage)
    aux = WindowStateManager(storage, label="aux")
    main.save(_window(width=800, height=600, x=1, y=2))
    aux.save(_window(width=1600, height=900, x=50, y=60))
    assert main.read()["width"] == 800 and main.read()["x"] == 1
    assert aux.read()["width"] == 1600 and aux.read()["x"] == 50


def test_corrupt_aux_does_not_affect_main(settings):
    storage = JsonStorage(settings.app_data_dir / "storage.json")
    storage.initialize()
    main = WindowStateManager(storage)
    main.save(_window(width=800, height=600))
    storage.set("__forge_window_state:aux", {"width": "bad", "height": 1})
    aux = WindowStateManager(storage, label="aux")
    assert aux.read() is None
    assert main.read()["width"] == 800


# --- Application wiring ---------------------------------------------------------------------

def test_application_manager_cache(settings):
    app = Application(settings)
    first = app.window_state_manager("aux")
    second = app.window_state_manager("aux")
    assert first is second
    assert app.window_state_manager() is app._window_state_manager


def test_restore_with_a_label_overlays_that_labels_geometry(settings):
    app = Application(settings)
    app.storage.initialize()
    app.window_state_manager("aux").save(_window(width=1440, height=900, x=30, y=40))
    kw: dict = {"width": 800, "height": 600}
    app._restore_window_state(_screen(), kw, label="aux")
    assert kw == {"width": 1440, "height": 900, "x": 30, "y": 40}, kw
    # the primary's key was NOT written by the aux save
    assert app.window_state_manager().read() is None


def test_open_window_closing_persists_under_its_label(settings):
    app = Application(settings)
    app.storage.initialize()
    handle = _window(width=1111, height=777, x=11, y=22, with_events=True)
    label = app.open_window(handle, label="aux")
    assert label == "aux"
    handle.events.closing.fire()
    stored = app.storage.get("__forge_window_state:aux")
    assert stored is not None and stored["width"] == 1111 and stored["x"] == 11, stored
    # primary key untouched
    assert app.storage.get(WINDOW_STATE_KEY) is None


def test_open_window_without_events_surface_is_safe(settings):
    """A handle with no events.closing must not break open_window."""
    app = Application(settings)
    app.storage.initialize()
    bare = _window()   # no .events at all
    assert app.open_window(bare, label="bare") == "bare"   # must not raise


def test_aux_geometry_survives_a_restart(settings):
    app1 = Application(settings)
    app1.storage.initialize()
    handle = _window(width=1333, height=888, x=5, y=6, with_events=True)
    app1.open_window(handle, label="panel")
    handle.events.closing.fire()

    app2 = Application(settings)
    app2.storage.initialize()
    kw: dict = {}
    app2._restore_window_state(_screen(), kw, label="panel")
    assert kw == {"width": 1333, "height": 888, "x": 5, "y": 6}, kw
    # the primary never learned about the panel
    assert app2.window_state_manager().read() is None