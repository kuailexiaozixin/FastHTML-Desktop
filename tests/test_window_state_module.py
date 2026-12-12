"""0.2.45 — window-state persistence lives in its own module (G05 god-object split).

Before 0.2.45, the 0.2.42 window-state save/restore logic was a block of ~80
lines embedded in application.py — one of the responsibilities that made it a
393-line god object (lifecycle + server + window + geometry + core API +
capability gate + storage + updater all in one file). Tauri's architecture
separates concerns into small crates; the first slice of that split moves the
window-state logic out.

0.2.45 creates window_state.py:
- WindowStateManager(storage): read / restore / save the persisted geometry;
- the WINDOW_STATE_KEY constant and the bounds moved there too;
- application.py keeps the thin delegates _restore_window_state /
  _save_window_state so the Application surface is unchanged, and re-exports
  WINDOW_STATE_KEY from the new module for import-path stability.

The behaviour is UNCHANGED — this is a pure relocation. The 23 existing
assertions in test_window_state_persistence.py must keep passing (they do,
and now import the bounds from window_state), and this file adds one structural
assertion that the split is real: the methods the old application.py owned are
no longer defined there.
"""
from __future__ import annotations

import inspect

import pytest

from fasthtml_desktop.application import Application
from fasthtml_desktop.settings import Settings
from fasthtml_desktop.window_state import (
    WINDOW_STATE_KEY,
    WindowStateManager,
    _WINDOW_MAX_SIDE,
    _WINDOW_MIN_SIDE,
    create_manager,
)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Split"\nslug="split"\nversion="1.0.0"\n'
        'identifier="com.x.split"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


# --- the split is real --------------------------------------------------------

def test_read_logic_is_no_longer_in_application(settings):
    """The private reader was moved to window_state; Application no longer owns it."""
    assert not hasattr(Application, "_read_window_state"), \
        "_read_window_state should live in WindowStateManager now"
    assert hasattr(WindowStateManager, "read"), \
        "WindowStateManager must expose the reader"


def test_bounds_live_in_the_new_module(settings):
    import fasthtml_desktop.application as app_mod
    assert hasattr(app_mod, "WINDOW_STATE_KEY"), "the key is re-exported for stability"
    assert app_mod.WINDOW_STATE_KEY == WINDOW_STATE_KEY
    # The bounds must be importable from the new module at their real values.
    assert _WINDOW_MIN_SIDE == 120 and _WINDOW_MAX_SIDE == 16384


# --- behaviour is unchanged ---------------------------------------------------

def test_manager_is_constructed_by_application(settings):
    app = Application(settings)
    assert isinstance(app._window_state_manager, WindowStateManager)


def test_save_read_round_trip_through_manager(settings):
    """Drive the manager directly — proving the logic is self-contained."""
    from fasthtml_desktop.storage import JsonStorage
    storage = JsonStorage(settings.app_data_dir / settings.storage.filename)
    storage.initialize()
    mgr = create_manager(storage)

    class _W:
        width, height, x, y = 900, 500, 10, 20
        maximized = True

    mgr.save(_W())
    kw = {}
    mgr.restore(_Screen(), kw)
    assert kw["width"] == 900 and kw["height"] == 500, kw
    assert kw["x"] == 10 and kw["y"] == 20, kw
    assert kw["maximized"] is True, kw
    assert kw["fullscreen"] is False, kw


def test_corrupt_payload_is_ignored_by_manager(settings):
    from fasthtml_desktop.storage import JsonStorage
    storage = JsonStorage(settings.app_data_dir / settings.storage.filename)
    storage.initialize()
    mgr = create_manager(storage)
    for bad in ({"width": "x"}, {"width": -1}, {"height": 0}, [1, 2], 42, None):
        storage.set(WINDOW_STATE_KEY, bad)
        kw = {"width": 1280, "height": 720}
        mgr.restore(_Screen(), kw)
        assert kw == {"width": 1280, "height": 720}, (bad, kw)


def test_offscreen_position_is_discarded(settings):
    from fasthtml_desktop.storage import JsonStorage
    storage = JsonStorage(settings.app_data_dir / settings.storage.filename)
    storage.initialize()
    mgr = create_manager(storage)
    storage.set(WINDOW_STATE_KEY, {"width": 800, "height": 600, "x": 5000, "y": 5000})
    kw = {}
    mgr.restore(_Screen(), kw)
    assert "x" not in kw and "y" not in kw, kw
    assert kw["width"] == 800, kw


def test_save_never_raises(settings):
    from fasthtml_desktop.storage import JsonStorage
    storage = JsonStorage(settings.app_data_dir / settings.storage.filename)
    storage.initialize()
    mgr = create_manager(storage)
    mgr.save(None)                     # must not raise


class _Screen:
    def __init__(self, w=1920, h=1080):
        self.width, self.height = w, h


def test_delegates_forward_to_the_manager(settings, monkeypatch):
    """Application._restore/_save are thin delegates, not copies of the logic."""
    app = Application(settings)
    seen = {}
    monkeypatch.setattr(app._window_state_manager, "restore",
                        lambda screen, kw, screens=None: seen.update(kw=kw, screens=screens))
    monkeypatch.setattr(app._window_state_manager, "save",
                        lambda window: seen.setdefault("window", window))
    kw = {"width": 1, "height": 1}
    app._restore_window_state(_Screen(), kw)
    app._save_window_state()
    assert seen.get("kw") is kw
    assert seen.get("window") is None


def test_restore_delegate_forwards_the_screen_list(settings, monkeypatch):
    """0.2.112: the delegate passes the monitor list through to the manager."""
    app = Application(settings)
    seen = {}
    monkeypatch.setattr(app._window_state_manager, "restore",
                        lambda screen, kw, screens=None: seen.update(
                            screens=screens, ok=True))
    others = [_Screen(), _Screen()]
    app._restore_window_state(_Screen(), {}, screens=others)
    assert seen.get("screens") is others, seen