"""0.2.77 — the tenth official plugin: system tray (Tauri tray-icon parity).

Before 0.2.77 the framework had no tray capability. A real tray host cannot be
stdlib-only, so this rides the optional [tray] extra (pystray) with the
0.2.59/0.2.60 contract: lazy probe, honest capability, errors naming the extra.

Each test is a mutation check: revert the 0.2.77 plugin and this file goes red.
Icon creation is exercised for real where possible; the pystray thread is
always torn down (remove in finally) so no ghost icon survives the suite.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import TrayPlugin
from fasthtml_desktop.settings import Settings
import fasthtml_desktop.plugins.tray_plugin as tray_mod


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="TR"\nslug="trt"\nversion="1.0.0"\n'
        'identifier="com.x.trt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    s.asset_dir.mkdir(parents=True, exist_ok=True)
    return s


@pytest.fixture
def app(settings):
    a = Application(settings, plugins=[TrayPlugin()])
    yield a
    # never leak a tray icon past the test
    a.bridge.call("tray.remove")


def _call(a, method, params=None):
    return a.bridge.call(method, params)


PYSTRAY_PRESENT = TrayPlugin._probe() is not None
needs_pystray = pytest.mark.skipif(not PYSTRAY_PRESENT, reason="需要 pystray（可选依赖 tray）")


def _make_logo(settings, size=(128, 128)):
    from PIL import Image
    logo = settings.asset_dir / "logo.png"
    Image.new("RGBA", size, (200, 30, 30, 255)).save(logo)
    return logo


# --- capability / backend -------------------------------------------------------------

def test_capability_reports_backend(app):
    cap = _call(app, "tray.capability")
    assert cap["ok"], cap
    assert cap["data"]["available"] is PYSTRAY_PRESENT
    assert cap["data"]["backend"] == ("pystray" if PYSTRAY_PRESENT else "")


def test_missing_backend_is_diagnosable(app, monkeypatch):
    monkeypatch.setattr(TrayPlugin, "_probe", staticmethod(lambda: None))
    cap = _call(app, "tray.capability")
    assert cap["data"]["available"] is False, cap
    res = _call(app, "tray.create", {})
    assert res["ok"] is False and res["error"]["code"] == "TRAY_BACKEND_MISSING", res
    assert "tray" in res["error"]["message"], res["error"]   # names the extra


# --- lifecycle -------------------------------------------------------------------------

@needs_pystray
def test_create_exists_remove_round_trip(app, settings):
    _make_logo(settings)
    assert _call(app, "tray.exists")["data"] is False
    created = _call(app, "tray.create", {"tooltip": "My App"})
    assert created["ok"] and created["data"] == {"created": True}, created
    assert _call(app, "tray.exists")["data"] is True
    removed = _call(app, "tray.remove")
    assert removed["data"] == {"removed": True}, removed
    assert _call(app, "tray.exists")["data"] is False
    # removing again is a clean False
    assert _call(app, "tray.remove")["data"] == {"removed": False}


@needs_pystray
def test_create_without_logo_still_works(app, settings):
    """No logo.png yet → the fallback glyph is used (create must not crash)."""
    assert not (settings.asset_dir / "logo.png").exists()
    res = _call(app, "tray.create", {})
    assert res["ok"], res


@needs_pystray
def test_double_create_is_refused(app, settings):
    _make_logo(settings)
    assert _call(app, "tray.create", {})["ok"] is True
    res = _call(app, "tray.create", {})
    assert res["ok"] is False and "已存在" in res["error"]["message"], res


@needs_pystray
def test_closing_event_removes_the_icon(app, settings):
    _make_logo(settings)
    _call(app, "tray.create", {})
    plugin = app.plugins[0]
    assert plugin._icon is not None
    plugin.on_event("closing")
    assert plugin._icon is None
    assert _call(app, "tray.exists")["data"] is False


@needs_pystray
def test_set_tooltip_and_visibility(app, settings):
    _make_logo(settings)
    _call(app, "tray.create", {"tooltip": "before"})
    plugin = app.plugins[0]
    assert plugin._icon.title == "before"
    assert _call(app, "tray.setTooltip", {"tooltip": "after"})["data"] == {"tooltip": "after"}
    assert plugin._icon.title == "after"
    vis = _call(app, "tray.setVisible", {"visible": False})
    assert vis["ok"], vis
    assert _call(app, "tray.setVisible", {"visible": True})["data"] == {"visible": True}


@needs_pystray
def test_menu_item_fires_the_event(app, settings, monkeypatch):
    """Menu activation emits through the bridge with the label (never raises)."""
    _make_logo(settings)
    seen = []
    monkeypatch.setattr(app.bridge, "emit",
                        lambda event, data, window=None: seen.append((event, data)))
    created = _call(app, "tray.create",
                    {"menu": [{"label": "Open", "event": "tray.opened"}]})
    assert created["ok"], created
    plugin = app.plugins[0]
    plugin._fire("tray.opened", "Open")   # the exact path the menu callback uses
    assert seen == [("tray.opened", {"label": "Open"})], seen


@needs_pystray
def test_fire_without_an_app_does_not_raise():
    plugin = TrayPlugin()
    plugin._app = None
    plugin._fire("anything", "label")   # must not raise


# --- validation ---------------------------------------------------------------------------

@needs_pystray
def test_set_tooltip_without_icon_is_refused(app):
    res = _call(app, "tray.setTooltip", {"tooltip": "x"})
    assert res["ok"] is False and "不存在" in res["error"]["message"], res


def test_bad_tooltip_type_is_invalid_params(app):
    res = _call(app, "tray.setTooltip", {"tooltip": 42})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_bad_visible_type_is_invalid_params(app, settings):
    res = _call(app, "tray.setVisible", {"visible": "yes"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


@needs_pystray
def test_bad_icon_path_outside_project_is_refused(app, settings, tmp_path):
    outside = tmp_path.parent / "outside.png"
    res = _call(app, "tray.create", {"iconPath": str(outside)})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "项目目录" in res["error"]["message"], res["error"]


@needs_pystray
def test_missing_icon_path_is_refused(app, settings, tmp_path):
    res = _call(app, "tray.create", {"iconPath": "nope.png"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "不存在" in res["error"]["message"], res["error"]


@needs_pystray
def test_bad_menu_is_refused(app, settings):
    _make_logo(settings)
    for bad in ("notalist", [{"label": "x"}], [{"event": "e"}], [{"label": "", "event": "e"}]):
        res = _call(app, "tray.create", {"menu": bad})
        assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (bad, res)


# --- gating ---------------------------------------------------------------------------------

def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[TrayPlugin()], core_api=[])
    res = app.bridge.call("tray.create", {})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings):
    app = Application(settings, plugins=[TrayPlugin()], core_api=["tray"])
    assert app.bridge.call("tray.capability")["ok"] is True


def test_per_window_narrowing_hides_the_plugin(settings):
    app = Application(settings, plugins=[TrayPlugin()])
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("tray.capability", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("tray.capability", window="main")["ok"] is True


def test_plugin_exposes_all_commands(settings):
    app = Application(settings, plugins=[TrayPlugin()])
    assert "tray" in app.plugin_names
    assert {
        "tray.capability", "tray.create", "tray.remove", "tray.exists",
        "tray.setTooltip", "tray.setVisible",
    } <= set(app.bridge.methods)


def test_tray_extra_is_declared():
    import pathlib
    import tomllib

    pyproject = pathlib.Path(__file__).resolve().parents[1] / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    extras = data["project"]["optional-dependencies"]
    assert "tray" in extras, f"a `tray` extra must be declared, got {sorted(extras)}"
    assert any("pystray" in dep for dep in extras["tray"]), extras["tray"]