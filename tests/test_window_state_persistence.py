"""0.2.42 — window geometry must survive a restart (Tauri window-state parity).

Before 0.2.42, window size/position were derived from settings.window.*_ratio on
EVERY launch, so a user's resized window was forgotten on restart. Tauri's
window-state plugin persists {width, height, x, y, maximized} on close and
restores it on open, clamped to the current screen.

0.2.42 adds the same round-trip through the existing JsonStorage:
- _save_window_state() on the `closing` event (geometry still readable then;
  after `closed` a backend may not report it);
- _restore_window_state() overlays it over the ratio defaults;
- a saved position that lands (partly) OFF-SCREEN — monitor unplugged, or the
  resolution shrank — is discarded rather than opening an invisible window;
- a corrupt/nonsense payload (non-int side, out-of-range side, wrong shape)
  falls back to defaults instead of opening a zero-size window;
- neither path may raise: closing must always succeed.

Each test is a mutation check: revert the 0.2.42 fix in application.py and
this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.application import (
    WINDOW_STATE_KEY,
    Application,
)
# 0.2.45: the bounds moved with the logic to window_state.py; import from there.
from fasthtml_desktop.window_state import _WINDOW_MAX_SIDE, _WINDOW_MIN_SIDE
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Win"\nslug="win"\nversion="1.0.0"\n'
        'identifier="com.x.win"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _Screen:
    def __init__(self, w=1920, h=1080):
        self.width = w
        self.height = h


@pytest.fixture
def app(settings):
    a = Application(settings)
    a.storage.initialize()
    return a


# --- restore ----------------------------------------------------------------

def test_restores_saved_geometry(app):
    app.storage.set(WINDOW_STATE_KEY, {"width": 800, "height": 600,
                                       "x": 40, "y": 80, "maximized": False})
    kw = {"width": 1280, "height": 720}
    app._restore_window_state(_Screen(), kw)
    assert kw["width"] == 800 and kw["height"] == 600, kw
    assert kw["x"] == 40 and kw["y"] == 80, kw


def test_no_saved_state_keeps_defaults(app, tmp_path):
    """A fresh app (no saved state anywhere) keeps the ratio defaults.

    `app` is function-scoped, so its storage file is fresh per test — there is
    genuinely no saved state to find."""
    kw = {"width": 1280, "height": 720}
    app._restore_window_state(_Screen(), kw)
    assert kw == {"width": 1280, "height": 720}, kw


def test_saved_size_clamped_to_current_screen(app):
    """A 4K geometry on a now-smaller screen must be clamped (core case)."""
    app.storage.set(WINDOW_STATE_KEY, {"width": 3840, "height": 2160})
    kw = {}
    app._restore_window_state(_Screen(1280, 800), kw)
    assert kw["width"] == 1280 and kw["height"] == 800, kw
    assert kw["width"] <= 1280 and kw["height"] <= 800


def test_offscreen_position_is_discarded(app):
    """A position outside the screen must NOT be applied (invisible window)."""
    app.storage.set(WINDOW_STATE_KEY, {"width": 800, "height": 600,
                                       "x": 5000, "y": 5000})
    kw = {}
    app._restore_window_state(_Screen(1280, 800), kw)
    assert "x" not in kw and "y" not in kw, kw
    assert kw["width"] == 800, kw      # the size still restores


def test_position_partially_visible_is_kept(app):
    """A position whose left edge is on-screen (body may cross the right
    edge) is a legitimate save point — Tauri keeps it."""
    app.storage.set(WINDOW_STATE_KEY, {"width": 800, "height": 600,
                                       "x": 800, "y": 400})
    # 800 is inside [0, 1280-120]: left edge visible, right edge crosses the
    # screen — but the title bar is reachable, so it's a real save point.
    kw = {}
    app._restore_window_state(_Screen(1280, 800), kw)
    assert kw.get("x") == 800 and kw.get("y") == 400, kw


def test_position_entirely_offscreen_is_discarded(app):
    """A position so far off that even the min side is invisible is dropped."""
    app.storage.set(WINDOW_STATE_KEY, {"width": 800, "height": 600,
                                       "x": 5000, "y": 5000})
    kw = {}
    app._restore_window_state(_Screen(1280, 800), kw)
    assert "x" not in kw and "y" not in kw, kw


@pytest.mark.parametrize("bad", [
    {"width": "800", "height": 600},
    {"width": 0, "height": 600},
    {"width": -5, "height": 600},
    {"width": _WINDOW_MAX_SIDE + 1, "height": 600},
    {"width": _WINDOW_MIN_SIDE - 1, "height": 600},
    {"width": True, "height": 600},
    {"width": 800},
    "not a dict",
    None,
    42,
])
def test_corrupt_state_falls_back_to_defaults(app, bad):
    app.storage.set(WINDOW_STATE_KEY, bad)
    kw = {"width": 1280, "height": 720}
    app._restore_window_state(_Screen(), kw)
    assert kw == {"width": 1280, "height": 720}, (bad, kw)


def test_maximized_flag_restores_and_conflicts_fullscreen(app):
    app.storage.set(WINDOW_STATE_KEY, {"width": 800, "height": 600, "maximized": True})
    kw = {"fullscreen": True}
    app._restore_window_state(_Screen(), kw)
    assert kw["maximized"] is True, kw
    assert kw["fullscreen"] is False, kw      # the two would fight


# --- save -------------------------------------------------------------------

class _FakeWindow:
    def __init__(self, w=1024, h=768, x=10, y=20, maximized=False):
        self.width, self.height, self.x, self.y = w, h, x, y
        self.maximized = maximized


def test_save_persists_the_live_geometry(app):
    app.window = _FakeWindow()
    app._save_window_state()
    saved = app.storage.get(WINDOW_STATE_KEY)
    assert saved == {"width": 1024, "height": 768, "x": 10, "y": 20,
                     "maximized": False}, saved


def test_round_trip(app):
    app.window = _FakeWindow(800, 600, 40, 80, True)
    app._save_window_state()
    kw = {}
    app._restore_window_state(_Screen(), kw)
    assert kw["width"] == 800 and kw["height"] == 600, kw
    assert kw["x"] == 40 and kw["y"] == 80, kw
    assert kw["maximized"] is True, kw
    # restoring a maximized state explicitly clears fullscreen (they conflict)
    assert kw["fullscreen"] is False, kw


def test_save_never_raises_when_window_is_gone(app):
    app.window = None
    app._save_window_state()          # must not raise


def test_save_never_raises_on_bad_geometry(app):
    class _Bad:
        width = property(lambda s: (_ for _ in ()).throw(ValueError("gone")))
        height = 100
        x = 0
        y = 0
        maximized = False

    app.window = _Bad()               # property raises
    app._save_window_state()          # must not raise


def test_save_never_raises_when_storage_readonly(app, monkeypatch):
    app.window = _FakeWindow()
    monkeypatch.setattr(app.storage, "set",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("read-only")))
    app._save_window_state()          # must not raise


# --- capability interaction (0.2.41) ---------------------------------------

def test_capability_gate_does_not_block_internal_saves(app):
    """core_api=[] gates the RPC surface, not the framework's own Python-level
    access. Internal save/restore therefore STILL work — they never go through
    the bridge. Assert that the internal write happens (proving the gate is
    scoped correctly), and that the bridge surface stayed empty."""
    gated = Application(app.settings, core_api=[])
    gated.storage.initialize()
    gated.window = _FakeWindow(1024, 768, 0, 0, False)
    gated._save_window_state()                  # internal access is not RPC
    assert gated.storage.get(WINDOW_STATE_KEY) == {
        "width": 1024, "height": 768, "x": 0, "y": 0, "maximized": False}
    # And the RPC surface is indeed empty (0.2.41's contract is unchanged).
    assert dict(gated.bridge.methods) == {}
    # The restore path, also internal, works against what we just saved.
    kw = {}
    gated._restore_window_state(_Screen(), kw)
    assert kw["width"] == 1024, kw