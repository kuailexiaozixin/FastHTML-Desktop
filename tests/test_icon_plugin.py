"""0.2.71 — icon generation is a plugin (the CLI's generator, bridge-exposed).

Before 0.2.71 the icon generator (commands/icon.py) was reachable only from the
CLI (`forge icon`). An app wanting a "regenerate icons" settings page had to
shell out or re-plumb a business method.

IconPlugin (namespace `icon`) exposes the same generator over the bridge:
  icon.capability / icon.generate {source, output?}

Safety/diagnostics pinned by tests:
  * PIL is probed LAZILY (the module imports it at top level): unavailable
    reports honestly and generate refuses naming the install — never an
    import crash at startup;
  * output is confined to the PROJECT ROOT (explicit output outside it is
    refused BEFORE any file is touched);
  * generator failures (missing source, non-square, <512) are INVALID_PARAMS
    carrying the generator's own message;
  * gating rides the SAME core_api mechanism.

Each test is a mutation check: revert the 0.2.71 plugin and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.commands import icon as icon_mod
from fasthtml_desktop.plugins import IconPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="IC"\nslug="ict"\nversion="1.0.0"\n'
        'identifier="com.x.ict"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    s.asset_dir.mkdir(parents=True, exist_ok=True)
    return s


@pytest.fixture
def app(settings):
    return Application(settings, plugins=[IconPlugin()])


def _call(app, method, params=None):
    return app.bridge.call(method, params)


def _make_image(path: Path, size=(512, 512)):
    from PIL import Image
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", size, (20, 40, 80, 255)).save(path)


# --- happy path -----------------------------------------------------------------

def test_generate_writes_the_three_icons(app, settings, tmp_path):
    src = tmp_path / "src.png"
    _make_image(src)
    res = _call(app, "icon.generate", {"source": str(src)})
    assert res["ok"], res
    names = [Path(p).name for p in res["data"]["generated"]]
    assert names == ["logo.png", "logo.ico", "logo.icns"], names
    for p in res["data"]["generated"]:
        assert Path(p).is_file() and Path(p).stat().st_size > 0, p
        # default output is the settings asset dir
        assert Path(p).parent == settings.asset_dir.resolve() or \
            Path(p).parent == settings.asset_dir, p


def test_generate_with_explicit_output_inside_project(app, settings, tmp_path):
    src = tmp_path / "src.png"
    _make_image(src)
    out = tmp_path / "custom-icons"
    res = _call(app, "icon.generate", {"source": str(src), "output": str(out)})
    assert res["ok"], res
    assert all(Path(p).parent == out.resolve() for p in res["data"]["generated"])


def test_generate_relative_output_resolves_inside_project(app, settings, tmp_path):
    src = tmp_path / "src.png"
    _make_image(src)
    res = _call(app, "icon.generate", {"source": str(src), "output": "gen/icons"})
    assert res["ok"], res
    assert (tmp_path / "gen" / "icons" / "logo.png").is_file()


# --- confinement -----------------------------------------------------------------

def test_output_outside_the_project_is_refused(app, tmp_path):
    src = tmp_path / "src.png"
    _make_image(src)
    outside = tmp_path.parent / "elsewhere-icons"
    res = _call(app, "icon.generate", {"source": str(src), "output": str(outside)})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "项目目录" in res["error"]["message"], res["error"]
    assert not outside.exists(), "no file may be created outside the project"


def test_output_traversal_is_refused(app, tmp_path):
    src = tmp_path / "src.png"
    _make_image(src)
    res = _call(app, "icon.generate",
                {"source": str(src), "output": "../escape-icons"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


# --- generator failures are diagnosable --------------------------------------------

def test_non_square_source_is_refused_with_the_size(settings, app, tmp_path):
    src = tmp_path / "wide.png"
    _make_image(src, size=(640, 480))
    res = _call(app, "icon.generate", {"source": str(src)})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "正方形" in res["error"]["message"] and "640" in res["error"]["message"], res["error"]


def test_too_small_source_is_refused(app, tmp_path):
    src = tmp_path / "small.png"
    _make_image(src, size=(256, 256))
    res = _call(app, "icon.generate", {"source": str(src)})
    assert res["ok"] is False and "512" in res["error"]["message"], res["error"]


def test_missing_source_is_refused(app, tmp_path):
    res = _call(app, "icon.generate", {"source": str(tmp_path / "nope.png")})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "找不到" in res["error"]["message"], res["error"]


def test_unreadable_image_is_refused(app, tmp_path):
    src = tmp_path / "bad.png"
    src.write_bytes(b"not an image at all")
    res = _call(app, "icon.generate", {"source": str(src)})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


# --- validation ---------------------------------------------------------------------

@pytest.mark.parametrize("bad", [None, "", "   ", 42])
def test_bad_source_is_invalid_params(app, bad):
    res = _call(app, "icon.generate", {"source": bad})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "source" in res["error"]["message"], res["error"]


@pytest.mark.parametrize("bad", [42, ["a"]])
def test_bad_output_type_is_invalid_params(app, tmp_path, bad):
    src = tmp_path / "src.png"
    _make_image(src)
    res = _call(app, "icon.generate", {"source": str(src), "output": bad})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "output" in res["error"]["message"], res["error"]


# --- capability / missing backend -----------------------------------------------------

def test_capability_reports_pillow(app):
    cap = _call(app, "icon.capability")
    assert cap["ok"], cap
    assert cap["data"] == {"available": True, "backend": "pillow"}, cap


def test_missing_pillow_is_diagnosable(app, monkeypatch):
    """Simulate Pillow absent: capability false + generate naming the install.

    The fake mimics the REAL _icon_module, which converts the ImportError
    into BridgeError(ICON_BACKEND_MISSING).
    """
    from fasthtml_desktop.bridge import BridgeError

    def _missing():
        raise BridgeError(
            "ICON_BACKEND_MISSING",
            "图标生成需要 Pillow（pip install pillow）；当前不可用：No module named 'PIL'",
        )

    inst = app.plugins[0]
    monkeypatch.setattr(type(inst), "_icon_module", lambda self: _missing())

    cap = _call(app, "icon.capability")
    assert cap["data"]["available"] is False, cap

    res = _call(app, "icon.generate", {"source": "/tmp/x.png"})
    assert res["ok"] is False and res["error"]["code"] == "ICON_BACKEND_MISSING", res
    assert "pillow" in res["error"]["message"].lower(), res["error"]


# --- gating ---------------------------------------------------------------------------------

def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[IconPlugin()], core_api=[])
    res = app.bridge.call("icon.generate", {"source": "x.png"})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings):
    app = Application(settings, plugins=[IconPlugin()], core_api=["icon"])
    assert app.bridge.call("icon.capability")["ok"] is True


def test_per_window_narrowing_hides_the_plugin(settings):
    app = Application(settings, plugins=[IconPlugin()])
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("icon.capability", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("icon.capability", window="main")["ok"] is True


def test_plugin_exposes_both_commands(settings):
    app = Application(settings, plugins=[IconPlugin()])
    assert "icon" in app.plugin_names
    assert {"icon.capability", "icon.generate"} <= set(app.bridge.methods)


def test_generator_itself_is_unchanged(app):
    """The plugin delegates: icon_mod.generate_icons still exists and works."""
    assert callable(icon_mod.generate_icons)
    assert callable(icon_mod.run)