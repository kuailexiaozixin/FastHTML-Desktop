"""0.2.86 — window geometry survives a full restart (end-to-end, disk round-trip).

0.2.42/0.2.45 unit-tested save/read/restore in isolation. This round proves the
COMPOSED behaviour a user actually experiences: app instance #1 saves its
geometry through its own manager, a brand-new Application over the same data
dir (fresh objects, same file on disk) restores it — plus the clamp/discard
rules and every corrupt-payload fallback, end to end.

Each test is a mutation check: break save/read/restore and this file goes red.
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
        '[project]\nname="WS"\nslug="wst"\nversion="1.0.0"\n'
        'identifier="com.x.wst"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    s.app_data_dir.mkdir(parents=True, exist_ok=True)
    return s


def _window(width=1280, height=800, x=100, y=200, maximized=False):
    return SimpleNamespace(width=width, height=height, x=x, y=y,
                           maximized=maximized)


def _screen(width=1920, height=1080):
    return SimpleNamespace(width=width, height=height)


def _restarted_app(settings):
    """A brand-new Application over the same data dir == a simulated restart."""
    app = Application(settings)
    app.storage.initialize()
    return app


# --- the restart round trip ----------------------------------------------------------

def test_geometry_and_position_survive_a_full_restart(settings):
    app1 = _restarted_app(settings)
    app1._window_state_manager.save(_window(width=1280, height=800, x=100, y=200))

    app2 = _restarted_app(settings)
    kw: dict = {"width": 800, "height": 600}
    app2._window_state_manager.restore(_screen(1920, 1080), kw)
    assert kw == {"width": 1280, "height": 800, "x": 100, "y": 200}, kw


def test_maximized_state_survives_restart_and_clears_fullscreen(settings):
    app1 = _restarted_app(settings)
    app1._window_state_manager.save(_window(maximized=True))

    app2 = _restarted_app(settings)
    kw: dict = {"width": 800, "height": 600, "fullscreen": True}
    app2._window_state_manager.restore(_screen(), kw)
    assert kw["maximized"] is True and kw["fullscreen"] is False, kw


def test_non_maximized_save_does_not_touch_a_caller_fullscreen_flag(settings):
    """A saved NON-maximized window must not clear the caller's fullscreen kwarg
    (restore only overlays what it persisted; it never clears unrelated flags)."""
    app1 = _restarted_app(settings)
    app1._window_state_manager.save(_window(maximized=False))

    app2 = _restarted_app(settings)
    kw: dict = {"width": 800, "height": 600, "fullscreen": True}
    app2._window_state_manager.restore(_screen(), kw)
    assert kw["fullscreen"] is True, kw     # the caller's intent is untouched
    assert "maximized" not in kw or kw["maximized"] is False


def test_maximized_flag_round_trips_through_the_manager(settings):
    """save(maximized=True) -> read() -> restore() sets kwarg maximized True."""
    app = _restarted_app(settings)
    manager = app._window_state_manager
    manager.save(_window(maximized=True))
    assert manager.read()["maximized"] is True
    kw: dict = {}
    manager.restore(_screen(), kw)
    assert kw.get("maximized") is True, kw


def test_non_maximized_round_trip_leaves_maximized_absent(settings):
    app = _restarted_app(settings)
    manager = app._window_state_manager
    manager.save(_window(maximized=False))
    kw: dict = {}
    manager.restore(_screen(), kw)
    assert kw.get("maximized") in (None, False), kw


def test_saved_state_is_really_on_disk(settings):
    """A brand-new JsonStorage over the same file sees the saved geometry."""
    app1 = _restarted_app(settings)
    app1._window_state_manager.save(_window(width=1024, height=768, x=10, y=20))

    fresh = JsonStorage(settings.app_data_dir / settings.storage.filename)
    fresh.initialize()
    stored = fresh.get(WINDOW_STATE_KEY)
    assert stored == {"width": 1024, "height": 768, "x": 10, "y": 20,
                      "maximized": False}, stored


def test_no_saved_state_leaves_defaults_untouched(settings):
    app = _restarted_app(settings)
    kw: dict = {"width": 800, "height": 600}
    app._window_state_manager.restore(_screen(), kw)
    assert kw == {"width": 800, "height": 600}, kw


# --- clamping / reachability ------------------------------------------------------------

def test_oversized_geometry_is_clamped_to_a_shrunk_screen(settings):
    app1 = _restarted_app(settings)
    app1._window_state_manager.save(_window(width=4000, height=3000, x=0, y=0))
    app2 = _restarted_app(settings)
    kw: dict = {}
    app2._window_state_manager.restore(_screen(width=1920, height=1080), kw)
    assert kw["width"] == 1920 and kw["height"] == 1080, kw


def test_offscreen_position_is_dropped_but_size_kept(settings):
    """A monitor was unplugged: position discarded, size kept (never invisible)."""
    app1 = _restarted_app(settings)
    app1._window_state_manager.save(_window(width=1280, height=800, x=99999, y=99999))
    app2 = _restarted_app(settings)
    kw: dict = {"width": 800, "height": 600}
    app2._window_state_manager.restore(_screen(1920, 1080), kw)
    assert kw["width"] == 1280 and kw["height"] == 800, kw
    assert "x" not in kw and "y" not in kw, kw


def test_unusable_screen_leaves_kwargs_untouched(settings):
    app1 = _restarted_app(settings)
    app1._window_state_manager.save(_window())
    app2 = _restarted_app(settings)
    kw: dict = {"width": 800, "height": 600}
    app2._window_state_manager.restore(SimpleNamespace(width=0, height=0), kw)
    assert kw == {"width": 800, "height": 600}, kw


# --- corrupt payloads ------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    "a string",
    42,
    {"width": 0, "height": 800},                       # below minimum side
    {"width": 99999, "height": 800},                   # above maximum side
    {"width": "800", "height": 800},                   # non-int side
    {"width": True, "height": 800},                    # bool is not an int here
    {"width": 800, "height": 800, "x": "left"},        # non-int position
    {"height": 800},                                   # missing width
])
def test_corrupt_payload_reads_as_none_and_restore_is_noop(settings, bad):
    app = _restarted_app(settings)
    app.storage.set(WINDOW_STATE_KEY, bad)
    manager = app._window_state_manager
    assert manager.read() is None, bad
    kw: dict = {"width": 800, "height": 600}
    manager.restore(_screen(), kw)
    assert kw == {"width": 800, "height": 600}, (bad, kw)


def test_garbage_storage_file_falls_back_silently(settings):
    """A storage file containing non-JSON: read() must not raise (manager catches)."""
    storage_file = settings.app_data_dir / settings.storage.filename
    storage_file.write_bytes(b"{ this is not json !!")
    manager = WindowStateManager(JsonStorage(storage_file))
    assert manager.read() is None
    kw: dict = {"width": 800, "height": 600}
    manager.restore(_screen(), kw)
    assert kw == {"width": 800, "height": 600}, kw


def test_storage_get_raising_is_caught_by_read(settings):
    """Any storage blow-up during read degrades to 'no saved state'."""
    class _ExplodingStorage:
        def get(self, key):
            raise RuntimeError("disk on fire")

    manager = WindowStateManager(_ExplodingStorage())  # type: ignore[arg-type]
    assert manager.read() is None


# --- save() exception safety ------------------------------------------------------------------

def test_save_swallows_a_broken_window(settings):
    app = _restarted_app(settings)

    class _BrokenWindow:
        @property
        def width(self):
            raise RuntimeError("backend gone")

        height = 800
        x = 0
        y = 0
        maximized = False

    app._window_state_manager.save(_BrokenWindow())   # must not raise
    assert app._window_state_manager.read() is None   # and nothing was stored


def test_save_none_window_is_a_noop(settings):
    app = _restarted_app(settings)
    app._window_state_manager.save(None)              # must not raise
    assert app._window_state_manager.read() is None