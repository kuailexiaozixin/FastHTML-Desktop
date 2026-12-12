"""0.2.91 — window.setSize / window.setPosition (geometry writers).

Before 0.2.91 the window group could READ geometry (window.getState) but not
WRITE it: an app that wants a "remember my size" or "snap to this monitor"
flow had to drop to pywebview directly. Tauri's window API has setSize/
setPosition; this adds both under the SAME label resolution and validation
discipline as window.getState (bounds mirror window_state's restore rails).

Each test is a mutation check: revert the 0.2.91 methods and this file goes red.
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
        '[project]\nname="WG"\nslug="wgt"\nversion="1.0.0"\n'
        'identifier="com.x.wgt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakeWindow:
    def __init__(self):
        self.width, self.height = 800, 600
        self.x, self.y = 10, 20
        self.on_top = False
        self.fullscreen = False
        self.resizes: list[tuple[int, int]] = []
        self.moves: list[tuple[int, int]] = []
        self.toggles = 0

    def resize(self, w, h):
        self.resizes.append((w, h))
        self.width, self.height = w, h

    def move(self, x, y):
        self.moves.append((x, y))
        self.x, self.y = x, y

    def toggle_fullscreen(self):
        self.toggles += 1
        self.fullscreen = not self.fullscreen


def _window_at(x=None, y=None, width=None, height=None, maximized=False):
    """A geometry-saveable window at a chosen position/size (0.2.112 tests)."""
    win = _FakeWindow()
    if x is not None:
        win.x = x
    if y is not None:
        win.y = y
    if width is not None:
        win.width = width
    if height is not None:
        win.height = height
    win.maximized = maximized
    return win


@pytest.fixture
def app(settings, monkeypatch):
    a = Application(settings)
    a.window = _FakeWindow()          # primary
    # 0.2.100: a maximal fake screen by default, so setSize's host-screen
    # clamp never fires unless a test installs its own smaller screen.
    _install_fake_webview(monkeypatch, [_screen(0, 0, 16384, 16384)])
    return a


def _call(a, method, params=None):
    return a.bridge.call(method, params)


# --- setSize -------------------------------------------------------------------------

def test_set_size_resizes_the_primary(app):
    res = _call(app, "window.setSize", {"width": 1280, "height": 720})
    assert res["ok"] and res["data"] == {"persisted": True, "clamped": False,
                                          "width": 1280, "height": 720}, res
    assert app.window.resizes == [(1280, 720)]
    # and getState reflects it (read/write coherence)
    state = _call(app, "window.getState")["data"]
    assert state["width"] == 1280 and state["height"] == 720, state


def test_set_size_accepts_the_bounds_boundaries(app):
    for w, h in ((120, 120), (16384, 16384)):
        res = _call(app, "window.setSize", {"width": w, "height": h})
        assert res["ok"], (w, h, res)
    assert app.window.resizes == [(120, 120), (16384, 16384)]


@pytest.mark.parametrize("params", [
    {"width": 119, "height": 600},                    # below minimum
    {"width": 16385, "height": 600},                  # above maximum
    {"width": 800, "height": 119},
    {"width": "800", "height": 600},                  # not an int
    {"width": True, "height": 600},                   # bool is not an int
    {"width": 800.5, "height": 600},                  # float
    {"width": 800},                                   # missing height
    {"height": 600},                                  # missing width
    {},                                               # both missing
])
def test_set_size_rejects_bad_geometry(app, params):
    res = _call(app, "window.setSize", params)
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (params, res)
    assert app.window.resizes == [], "no resize may happen on invalid input"


def test_set_size_error_names_the_field(app):
    res = _call(app, "window.setSize", {"width": 119, "height": 600})
    assert "width" in res["error"]["message"], res["error"]


# --- setPosition ----------------------------------------------------------------------

def test_set_position_moves_the_primary(app):
    res = _call(app, "window.setPosition", {"x": -1920, "y": 1080})
    assert res["ok"] and res["data"] == {"persisted": True}, res
    assert app.window.moves == [(-1920, 1080)]


def test_set_position_allows_negative_coordinates(app):
    """Multi-monitor: negative x/y are legitimate (unlike sizes)."""
    res = _call(app, "window.setPosition", {"x": -100, "y": -50})
    assert res["ok"], res
    assert app.window.moves == [(-100, -50)]


@pytest.mark.parametrize("params", [
    {"x": 100001, "y": 0},       # beyond the sanity magnitude
    {"x": 0, "y": -100001},
    {"x": "left", "y": 0},       # not an int
    {"x": 1.5, "y": 0},          # float
    {"x": 0},                    # missing y
])
def test_set_position_rejects_bad_geometry(app, params):
    res = _call(app, "window.setPosition", params)
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (params, res)
    assert app.window.moves == [], "no move may happen on invalid input"


# --- labels -----------------------------------------------------------------------------

def test_set_size_with_a_label_targets_that_window(app):
    secondary = _FakeWindow()
    app.open_window(secondary, label="aux")
    res = _call(app, "window.setSize",
                {"width": 640, "height": 480, "window": "aux"})
    assert res["ok"], res
    assert secondary.resizes == [(640, 480)]
    assert app.window.resizes == [], "the primary must be untouched"


def test_set_position_with_a_label_targets_that_window(app):
    secondary = _FakeWindow()
    app.open_window(secondary, label="aux")
    res = _call(app, "window.setPosition",
                {"x": 300, "y": 400, "window": "aux"})
    assert res["ok"], res
    assert secondary.moves == [(300, 400)]
    assert app.window.moves == []


def test_unknown_label_is_refused(app):
    res = _call(app, "window.setSize",
                {"width": 800, "height": 600, "window": "ghost"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "ghost" in res["error"]["message"], res["error"]


# --- gating ---------------------------------------------------------------------------------

def test_geometry_writers_are_gated_with_the_window_group(settings):
    app = Application(settings, core_api=["storage"])
    for method in ("window.setSize", "window.setPosition"):
        res = app.bridge.call(method, {"width": 800, "height": 600, "x": 0, "y": 0})
        assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", (method, res)


def test_geometry_writers_granted_with_the_window_group(settings):
    app = Application(settings, core_api=["window"])
    app.window = _FakeWindow()
    assert "window.setSize" in app.bridge.methods
    assert "window.setPosition" in app.bridge.methods
    assert _call(app, "window.setSize", {"width": 800, "height": 600})["ok"] is True


def test_window_group_now_has_twelve_commands(settings):
    register = Application(settings)
    window_methods = {m for m in register.bridge.methods if m.startswith("window.")}
    assert window_methods == {
        "window.getState", "window.minimize", "window.maximize", "window.restore",
        "window.toggleFullscreen", "window.close",
        "window.setSize", "window.setPosition", "window.setFullscreen",
        "window.getMonitor", "window.getAllMonitors", "window.setMonitor",
    }, window_methods


# --- write-through persistence (0.2.92) -------------------------------------------------------

def test_set_size_persists_immediately_without_a_close(app):
    """The new size is on disk NOW — a crash before close cannot lose it."""
    res = _call(app, "window.setSize", {"width": 1440, "height": 900})
    assert res["data"] == {"persisted": True, "clamped": False,
                            "width": 1440, "height": 900}, res
    stored = app.window_state_manager().read()
    assert stored is not None and stored["width"] == 1440 and stored["height"] == 900, stored


def test_set_position_persists_immediately(app):
    res = _call(app, "window.setPosition", {"x": 321, "y": 654})
    assert res["data"] == {"persisted": True}, res
    stored = app.window_state_manager().read()
    assert stored is not None and stored["x"] == 321 and stored["y"] == 654, stored


def test_write_through_uses_the_labels_own_key(app, settings):
    secondary = _FakeWindow()
    app.open_window(secondary, label="aux")
    res = _call(app, "window.setSize",
                {"width": 640, "height": 480, "window": "aux"})
    assert res["data"] == {"persisted": True, "clamped": False,
                            "width": 640, "height": 480}, res
    assert app.storage.get("__forge_window_state:aux") is not None
    assert app.storage.get("__forge_window_state") is None   # primary untouched


def test_persisted_geometry_survives_into_a_fresh_application(app, settings):
    """Write-through + restart: the new size is restored without any close-save."""
    _call(app, "window.setSize", {"width": 1600, "height": 1000})
    app2 = Application(settings)
    app2.storage.initialize()
    restored = app2.window_state_manager().read()
    assert restored is not None and restored["width"] == 1600, restored


def test_without_a_persister_the_move_happens_but_reports_unpersisted(settings, monkeypatch):
    """Standalone SystemService (no Application wiring): resize happens,
    persisted=False is reported honestly."""
    from fasthtml_desktop.services.system import SystemService

    _install_fake_webview(monkeypatch, [_screen(0, 0, 16384, 16384)])
    fake = _FakeWindow()
    svc = SystemService(settings, lambda: fake)
    result = svc.set_window_size(width=1024, height=768)
    assert result == {"persisted": False, "clamped": False,
                      "width": 1024, "height": 768}, result
    assert fake.resizes == [(1024, 768)]


def test_storage_failure_reports_unpersisted_but_still_resizes(app, monkeypatch):
    """A throwing store must not block (or undo) the resize itself."""
    def _explode(key, value):
        raise RuntimeError("disk full")

    monkeypatch.setattr(app.storage, "set", _explode)
    res = _call(app, "window.setSize", {"width": 1024, "height": 768})
    assert res["ok"] and res["data"] == {"persisted": False, "clamped": False,
                                                     "width": 1024, "height": 768}, res
    assert app.window.resizes == [(1024, 768)]


# --- setFullscreen (0.2.94): explicit, idempotent -------------------------------------------

def test_set_fullscreen_enters_on_true(app):
    res = _call(app, "window.setFullscreen", {"fullscreen": True})
    assert res["ok"] and res["data"] is True, res
    assert app.window.fullscreen is True and app.window.toggles == 1


def test_set_fullscreen_is_idempotent(app):
    """set-true twice = ONE toggle (toggleFullscreen could never promise this)."""
    _call(app, "window.setFullscreen", {"fullscreen": True})
    res = _call(app, "window.setFullscreen", {"fullscreen": True})
    assert res["ok"] and res["data"] is True, res
    assert app.window.fullscreen is True and app.window.toggles == 1


def test_set_fullscreen_false_when_already_windowed_is_noop(app):
    res = _call(app, "window.setFullscreen", {"fullscreen": False})
    assert res["ok"] and res["data"] is True, res
    assert app.window.fullscreen is False and app.window.toggles == 0


def test_set_fullscreen_false_exits_fullscreen(app):
    _call(app, "window.setFullscreen", {"fullscreen": True})
    assert _call(app, "window.setFullscreen", {"fullscreen": False})["ok"] is True
    assert app.window.fullscreen is False and app.window.toggles == 2


@pytest.mark.parametrize("bad", ["yes", 1, 0, None])
def test_set_fullscreen_bad_type_is_invalid_params(app, bad):
    res = _call(app, "window.setFullscreen", {"fullscreen": bad})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (bad, res)
    assert "fullscreen" in res["error"]["message"], res["error"]
    assert app.window.toggles == 0


def test_set_fullscreen_missing_field_is_invalid_params(app):
    res = _call(app, "window.setFullscreen", {})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert app.window.toggles == 0


def test_set_fullscreen_with_label_targets_that_window(app):
    secondary = _FakeWindow()
    app.open_window(secondary, label="aux")
    res = _call(app, "window.setFullscreen",
                {"fullscreen": True, "window": "aux"})
    assert res["ok"], res
    assert secondary.fullscreen is True and secondary.toggles == 1
    assert app.window.toggles == 0


def test_set_fullscreen_unknown_label_is_refused(app):
    res = _call(app, "window.setFullscreen",
                {"fullscreen": True, "window": "ghost"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_set_fullscreen_is_gated_with_the_window_group(settings):
    app = Application(settings, core_api=["storage"])
    res = app.bridge.call("window.setFullscreen", {"fullscreen": True})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


# --- getMonitor (0.2.97): which screen hosts the window --------------------------------
#
# The method imports pywebview INSIDE the call, so stubbing sys.modules["webview"]
# swaps the screen list deterministically (no GUI needed).

def _install_fake_webview(monkeypatch, screens):
    import sys as _sys
    import types as _types

    fake = _types.SimpleNamespace(screens=screens)
    monkeypatch.setitem(_sys.modules, "webview", fake)
    return fake


def _screen(x, y, w, h, scale=None):
    scr = SimpleNamespace(x=x, y=y, width=w, height=h)
    if scale is not None:
        scr.scale = scale
    return scr


def test_get_monitor_reports_the_containing_screen(app, monkeypatch):
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 2560, 1440, scale=1.25),
    ])
    app.window.x, app.window.y = 2000, 100        # center on the second screen
    res = _call(app, "window.getMonitor")
    assert res["ok"], res
    assert res["data"] == {"x": 1920, "y": 0, "width": 2560, "height": 1440,
                           "scaleFactor": 1.25}, res["data"]


def test_get_monitor_uses_the_center_for_straddling_windows(app, monkeypatch):
    """A window crossing the boundary reports the screen its CENTER sits on."""
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 1920, 1080),
    ])
    app.window.width = 800
    app.window.x = 1700                            # center 2100 -> second screen
    res = _call(app, "window.getMonitor")
    assert res["data"]["x"] == 1920, res["data"]
    app.window.x = 1200                            # center 1600 -> first screen
    res2 = _call(app, "window.getMonitor")
    assert res2["data"]["x"] == 0, res2["data"]


def test_get_monitor_offscreen_window_reports_the_nearest(app, monkeypatch):
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 1920, 1080),
    ])
    app.window.x, app.window.y = 9000, 9000        # nowhere — nearest wins
    res = _call(app, "window.getMonitor")
    assert res["data"]["x"] == 1920, res["data"]    # nearer the right-hand screen


def test_get_monitor_scale_defaults_to_one(app, monkeypatch):
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1280, 720)])
    res = _call(app, "window.getMonitor")
    assert res["data"]["scaleFactor"] == 1.0, res["data"]


def test_get_monitor_no_screens_is_unavailable(app, monkeypatch):
    _install_fake_webview(monkeypatch, [])
    res = _call(app, "window.getMonitor")
    assert res["ok"] is False and res["error"]["code"] == "MONITOR_UNAVAILABLE", res


def test_get_monitor_without_pywebview_is_unavailable(app, monkeypatch):
    import sys as _sys
    monkeypatch.setitem(_sys.modules, "webview", None)   # import -> ImportError
    res = _call(app, "window.getMonitor")
    assert res["ok"] is False and res["error"]["code"] == "MONITOR_UNAVAILABLE", res


def test_get_monitor_with_label_targets_that_window(app, monkeypatch):
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 1920, 1080),
    ])
    secondary = _FakeWindow()
    secondary.x, secondary.y = 2500, 100
    app.open_window(secondary, label="aux")
    res = _call(app, "window.getMonitor", {"window": "aux"})
    assert res["data"]["x"] == 1920, res["data"]
    # primary unchanged in this regard (its own call still reports screen 1)
    assert _call(app, "window.getMonitor")["data"]["x"] == 0


def test_get_monitor_unknown_label_is_refused(app, monkeypatch):
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1920, 1080)])
    res = _call(app, "window.getMonitor", {"window": "ghost"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_get_monitor_is_gated_with_the_window_group(settings):
    app = Application(settings, core_api=["storage"])
    res = app.bridge.call("window.getMonitor")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


# --- getAllMonitors (0.2.98): the full list ----------------------------------------------

def test_get_all_monitors_returns_every_screen_in_order(app, monkeypatch):
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 2560, 1440, scale=1.25),
        _screen(-1280, 0, 1280, 1024),
    ])
    res = _call(app, "window.getAllMonitors")
    assert res["ok"], res
    assert res["data"] == [
        {"x": 0, "y": 0, "width": 1920, "height": 1080, "scaleFactor": 1.0},
        {"x": 1920, "y": 0, "width": 2560, "height": 1440, "scaleFactor": 1.25},
        {"x": -1280, "y": 0, "width": 1280, "height": 1024, "scaleFactor": 1.0},
    ], res["data"]


def test_get_all_monitors_matches_get_monitor_shape(app, monkeypatch):
    """List entries and the single-screen read share ONE description shape."""
    _install_fake_webview(monkeypatch, [_screen(100, 50, 1600, 900, scale=2.0)])
    listed = _call(app, "window.getAllMonitors")["data"]
    single = _call(app, "window.getMonitor")["data"]
    assert listed == [single], (listed, single)


def test_get_all_monitors_no_screens_is_unavailable(app, monkeypatch):
    _install_fake_webview(monkeypatch, [])
    res = _call(app, "window.getAllMonitors")
    assert res["ok"] is False and res["error"]["code"] == "MONITOR_UNAVAILABLE", res


def test_get_all_monitors_without_pywebview_is_unavailable(app, monkeypatch):
    import sys as _sys
    monkeypatch.setitem(_sys.modules, "webview", None)
    res = _call(app, "window.getAllMonitors")
    assert res["ok"] is False and res["error"]["code"] == "MONITOR_UNAVAILABLE", res


def test_get_all_monitors_is_gated_with_the_window_group(settings):
    app = Application(settings, core_api=["storage"])
    res = app.bridge.call("window.getAllMonitors")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


# --- setMonitor (0.2.99): move a window to a chosen monitor's center ---------------------------

def test_set_monitor_centers_the_window_on_the_target(app, monkeypatch):
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 2560, 1440),
    ])
    # window is 800x600 (fixture default); second screen center = (1920+1280, 720)
    res = _call(app, "window.setMonitor", {"monitor": 1})
    assert res["ok"] and res["data"] == {"persisted": True}, res
    assert app.window.moves == [(1920 + (2560 - 800) // 2, (1440 - 600) // 2)], app.window.moves


def test_set_monitor_oversized_window_aligns_to_origin(app, monkeypatch):
    """A window larger than the screen aligns to its origin (never negative)."""
    _install_fake_webview(monkeypatch, [_screen(100, 50, 1280, 720)])
    app.window.width, app.window.height = 2000, 900
    res = _call(app, "window.setMonitor", {"monitor": 0})
    assert res["ok"], res
    assert app.window.moves == [(100, 50)], app.window.moves


def test_set_monitor_then_get_monitor_agree(app, monkeypatch):
    """After setMonitor(1), getMonitor reports screen 1 (write/read coherence)."""
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 1920, 1080),
    ])
    assert _call(app, "window.setMonitor", {"monitor": 1})["ok"] is True
    assert _call(app, "window.getMonitor")["data"]["x"] == 1920


@pytest.mark.parametrize("bad", ["0", 1.5, True, None])
def test_set_monitor_bad_index_type_is_invalid_params(app, monkeypatch, bad):
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1920, 1080)])
    res = _call(app, "window.setMonitor", {"monitor": bad})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (bad, res)
    assert "monitor" in res["error"]["message"], res["error"]
    assert app.window.moves == []


@pytest.mark.parametrize("bad_index", [-1, 1, 99])
def test_set_monitor_out_of_range_is_invalid_params(app, monkeypatch, bad_index):
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1920, 1080)])   # only index 0 valid
    res = _call(app, "window.setMonitor", {"monitor": bad_index})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (bad_index, res)
    assert "显示器" in res["error"]["message"], res["error"]
    assert app.window.moves == []


def test_set_monitor_missing_field_is_invalid_params(app, monkeypatch):
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1920, 1080)])
    res = _call(app, "window.setMonitor", {})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "monitor" in res["error"]["message"], res["error"]
    assert app.window.moves == []


def test_set_monitor_with_label_targets_that_window(app, monkeypatch):
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 1920, 1080),
    ])
    secondary = _FakeWindow()
    app.open_window(secondary, label="aux")
    res = _call(app, "window.setMonitor", {"monitor": 1, "window": "aux"})
    assert res["ok"], res
    assert secondary.moves == [(1920 + (1920 - 800) // 2, (1080 - 600) // 2)], secondary.moves
    assert app.window.moves == []


def test_set_monitor_persists_under_the_windows_own_label(app, monkeypatch):
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1920, 1080)])
    secondary = _FakeWindow()
    app.open_window(secondary, label="aux")
    res = _call(app, "window.setMonitor", {"monitor": 0, "window": "aux"})
    assert res["data"] == {"persisted": True}, res
    assert app.storage.get("__forge_window_state:aux") is not None
    assert app.storage.get("__forge_window_state") is None


def test_set_monitor_persisted_coordinates_are_the_new_position(app, monkeypatch):
    """Write-through stores the CENTER coordinates the move actually applied."""
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 2560, 1440),
    ])
    res = _call(app, "window.setMonitor", {"monitor": 1})
    assert res["ok"] and res["data"]["persisted"] is True, res
    stored = app.window_state_manager().read()
    # the fake window's 800x600 centered on the 2560x1440 second screen:
    new_x, new_y = app.window.moves[-1]
    assert stored["x"] == new_x and stored["y"] == new_y, (stored, app.window.moves)
    assert (stored["x"], stored["y"]) == (1920 + (2560 - 800) // 2, (1440 - 600) // 2), stored


def test_set_monitor_survives_a_restart(app, monkeypatch):
    """A moved window opens on the SAME monitor after a restart (disk round-trip)."""
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 1920, 1080),
    ])
    assert _call(app, "window.setMonitor", {"monitor": 1})["ok"] is True

    app2 = Application(app.settings)
    app2.storage.initialize()
    kw: dict = {}
    app2._restore_window_state(_screen(0, 0, 1920, 1080), kw,
                               screens=[_screen(0, 0, 1920, 1080),
                                        _screen(1920, 0, 1920, 1080)])
    assert kw["x"] == 1920 + (1920 - 800) // 2 and kw["y"] == (1080 - 600) // 2, kw
    assert app2.window_state_manager().read()["x"] == kw["x"], kw


# --- multi-monitor restore (0.2.112): the second screen is a first-class home ---------------

def test_restore_with_screens_keeps_a_secondary_monitor_position(settings):
    """The defect this round fixes: a window parked on screen 1 was DISCARDED
    before 0.2.112, because restore only saw the primary screen."""
    app = Application(settings)
    app.storage.initialize()
    app.window_state_manager().save(_window_at(width=800, height=600, x=2000, y=100))
    kw: dict = {}
    screens = [_screen(0, 0, 1920, 1080), _screen(1920, 0, 1920, 1080)]
    app._restore_window_state(screens[0], kw, screens=screens)
    assert kw.get("x") == 2000 and kw.get("y") == 100, kw


def test_restore_without_screens_is_byte_identical_to_the_old_rule(settings):
    """No screens list: the historical single-screen reachability applies."""
    app = Application(settings)
    app.storage.initialize()
    app.window_state_manager().save(_window_at(width=800, height=600, x=2000, y=100))
    kw: dict = {}
    app._restore_window_state(_screen(0, 0, 1920, 1080), kw)   # no screens arg
    assert "x" not in kw and "y" not in kw, kw                  # off the primary -> dropped
    assert kw["width"] == 800


def test_restore_clamps_against_the_hosting_monitor(settings):
    """An oversized window saved on a small second screen clamps to THAT screen,
    not the primary (which would open a huge window on the main display)."""
    app = Application(settings)
    app.storage.initialize()
    app.window_state_manager().save(_window_at(width=4000, height=3000, x=2000, y=100))
    kw: dict = {}
    screens = [_screen(0, 0, 1920, 1080), _screen(1920, 0, 1280, 720)]
    app._restore_window_state(screens[0], kw, screens=screens)
    assert (kw["width"], kw["height"]) == (1280, 720), kw


def test_restore_offscreen_on_every_monitor_is_dropped(settings):
    """A position reachable on NO monitor (all unplugged) stays dropped."""
    app = Application(settings)
    app.storage.initialize()
    app.window_state_manager().save(_window_at(width=800, height=600, x=9000, y=9000))
    kw: dict = {}
    screens = [_screen(0, 0, 1920, 1080), _screen(1920, 0, 1920, 1080)]
    app._restore_window_state(screens[0], kw, screens=screens)
    assert "x" not in kw and "y" not in kw, kw


def test_set_monitor_no_screens_is_unavailable(app, monkeypatch):
    _install_fake_webview(monkeypatch, [])
    res = _call(app, "window.setMonitor", {"monitor": 0})
    assert res["ok"] is False and res["error"]["code"] == "MONITOR_UNAVAILABLE", res
    assert app.window.moves == []


def test_set_monitor_is_gated_with_the_window_group(settings):
    app = Application(settings, core_api=["storage"])
    res = app.bridge.call("window.setMonitor", {"monitor": 0})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


# --- setSize host-screen clamp (0.2.100) ----------------------------------------------------

def test_set_size_clamps_to_the_hosting_screen(app, monkeypatch):
    """Oversized vs the host screen: resized, clamped, resized again — reported."""
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1920, 1080)])
    app.window.x, app.window.y = 100, 100
    res = _call(app, "window.setSize", {"width": 4000, "height": 3000})
    assert res["ok"], res
    assert res["data"]["clamped"] is True, res["data"]
    assert res["data"]["width"] == 1920 and res["data"]["height"] == 1080, res["data"]
    assert app.window.resizes == [(4000, 3000), (1920, 1080)], app.window.resizes


def test_set_size_within_bounds_is_not_clamped(app, monkeypatch):
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1920, 1080)])
    res = _call(app, "window.setSize", {"width": 1280, "height": 720})
    assert res["data"]["clamped"] is False, res["data"]
    assert app.window.resizes == [(1280, 720)], app.window.resizes


def test_set_size_clamps_against_the_screen_the_center_is_on(app, monkeypatch):
    """Two screens: the clamp uses the CENTER-hosting screen (post-resize)."""
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 1280, 720),          # smaller second screen
    ])
    app.window.x, app.window.y = 2100, 100     # center on the small screen
    res = _call(app, "window.setSize", {"width": 2000, "height": 900})
    assert res["data"]["clamped"] is True, res["data"]
    assert (res["data"]["width"], res["data"]["height"]) == (1280, 720), res["data"]


def test_set_size_without_screens_keeps_the_requested_size(app, monkeypatch):
    """No screens to fit against: size stands, clamped=False, no error."""
    _install_fake_webview(monkeypatch, [])
    res = _call(app, "window.setSize", {"width": 4000, "height": 3000})
    assert res["ok"], res
    assert res["data"]["clamped"] is False, res["data"]
    assert (res["data"]["width"], res["data"]["height"]) == (4000, 3000), res["data"]
    assert app.window.resizes == [(4000, 3000)], app.window.resizes


def test_clamped_size_is_what_gets_persisted(app, monkeypatch):
    """Write-through stores the CLAMPED size (restore re-accepts it unchanged)."""
    _install_fake_webview(monkeypatch, [_screen(0, 0, 1920, 1080)])
    res = _call(app, "window.setSize", {"width": 4000, "height": 3000})
    assert res["data"]["persisted"] is True, res["data"]
    stored = app.window_state_manager().read()
    assert (stored["width"], stored["height"]) == (1920, 1080), stored


# --- getState enrichment (0.2.106): fullscreen + hosting monitor index ---------------------

def test_get_state_reports_fullscreen(app):
    assert _call(app, "window.getState")["data"]["fullscreen"] is False
    app.window.fullscreen = True
    assert _call(app, "window.getState")["data"]["fullscreen"] is True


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


def test_get_state_reports_the_hosting_monitor_index(app, monkeypatch):
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 1920, 1080),
    ])
    app.window.x, app.window.y = 2000, 100     # center on the second screen
    state = _call(app, "window.getState")["data"]
    assert state["monitor"] == 1, state


def test_get_state_monitor_agrees_with_get_monitor(app, monkeypatch):
    """The index in getState and getMonitor describe the SAME screen."""
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 2560, 1440),
    ])
    app.window.x, app.window.y = 2100, 100
    state = _call(app, "window.getState")["data"]
    monitors = _call(app, "window.getAllMonitors")["data"]
    assert monitors[state["monitor"]]["x"] == 1920, (state, monitors)
    assert _call(app, "window.getMonitor")["data"] == monitors[state["monitor"]]


def test_get_state_monitor_is_none_without_screens(app, monkeypatch):
    """Screens unavailable: monitor is None, the rest of state still reads."""
    _install_fake_webview(monkeypatch, [])
    state = _call(app, "window.getState")["data"]
    assert state["monitor"] is None, state
    assert state["width"] == 800 and state["fullscreen"] is False, state


def test_get_state_monitor_offscreen_uses_nearest(app, monkeypatch):
    _install_fake_webview(monkeypatch, [
        _screen(0, 0, 1920, 1080),
        _screen(1920, 0, 1920, 1080),
    ])
    app.window.x, app.window.y = 9000, 9000
    assert _call(app, "window.getState")["data"]["monitor"] == 1