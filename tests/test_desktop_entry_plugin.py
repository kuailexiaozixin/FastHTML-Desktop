"""0.2.63 — desktop entries/launchers are now a plugin ("desktop-integration" parity).

Before 0.2.63, `desktop/entries.py`'s functions (create_entry, create_launcher,
remove_entry, entry_exists, launcher_name, launcher_path) were bare module
functions: callable from Python, but NOT from the app's JavaScript UI. Tauri
exposes the equivalent as the desktop-integration plugin.

DesktopEntryPlugin (namespace `desktop`) wraps them as ordinary plugin
commands, so:
  * gated exactly like any other group (core_api=["desktop"] grants ONLY this);
  * callable from the UI via forge.call("desktop.createEntry", {name, command});
  * validated at the plugin boundary — a plugin-level INVALID_PARAMS with a
    field name beats the bridge's generic INTERNAL_ERROR envelope (the 0.2.35
    lesson);
  * the underlying functions are UNCHANGED: the plugin is a thin, validated
    RPC veneer, not a rewrite of the integration logic.

Each test is a mutation check: revert the 0.2.63 change and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.desktop import entries
from fasthtml_desktop.plugins import DesktopEntryPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="DE"\nslug="det"\nversion="1.0.0"\n'
        'identifier="com.x.det"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture(autouse=True)
def linux(monkeypatch, tmp_path):
    class _P:
        @staticmethod
        def system():
            return "Linux"
    monkeypatch.setattr(entries, "platform", _P)
    monkeypatch.setattr(entries, "_linux_apps_dir", lambda: tmp_path / "apps")
    monkeypatch.setattr(entries, "_linux_icons_dir", lambda: tmp_path / "icons")
    monkeypatch.setattr(entries, "_launcher_dir", lambda: tmp_path / "bin")
    return tmp_path


@pytest.fixture
def app(settings):
    return Application(settings, plugins=[DesktopEntryPlugin()])


def _call(app, method, params=None):
    return app.bridge.call(method, params)


# --- createEntry ---------------------------------------------------------------

def test_create_entry_writes_a_real_desktop_file(app, tmp_path):
    res = _call(app, "desktop.createEntry",
                {"name": "My App", "command": "/usr/bin/app", "comment": "desc"})
    assert res["ok"], res
    path = Path(res["data"]["path"])
    assert path.is_file() and path.suffix == ".desktop", path
    body = path.read_text(encoding="utf-8")
    assert "Name=My App" in body and "Exec=/usr/bin/app" in body and "Comment=desc" in body, body


def test_entry_exists_reflects_reality(app, tmp_path):
    assert _call(app, "desktop.entryExists", {"name": "My App"})["data"] is False
    _call(app, "desktop.createEntry", {"name": "My App", "command": "/usr/bin/app"})
    assert _call(app, "desktop.entryExists", {"name": "My App"})["data"] is True


def test_remove_entry_deletes_and_reports(app):
    _call(app, "desktop.createEntry", {"name": "My App", "command": "/usr/bin/app"})
    res = _call(app, "desktop.removeEntry", {"name": "My App"})
    assert res["ok"] and res["data"] is True, res
    assert _call(app, "desktop.entryExists", {"name": "My App"})["data"] is False
    # removing again is a clean False, not an error
    assert _call(app, "desktop.removeEntry", {"name": "My App"})["data"] is False


def test_create_launcher_writes_an_executable(app, tmp_path):
    res = _call(app, "desktop.createLauncher", {"name": "My App", "command": "/usr/bin/app"})
    assert res["ok"], res
    launcher = Path(res["data"]["path"])
    assert launcher.exists() and launcher.name == "my-app-open"
    assert "exec /usr/bin/app" in launcher.read_text(encoding="utf-8")


def test_launcher_name_is_the_slugged_name(app):
    assert _call(app, "desktop.launcherName", {"name": "My App"})["data"] == "my-app-open"


def test_launcher_path_is_absolute_and_inside_the_launcher_dir(app, tmp_path):
    res = _call(app, "desktop.launcherPath", {"name": "My App"})
    path = Path(res["data"]["path"])
    assert path.is_absolute() and path.parent == tmp_path / "bin", path
    assert path.name == "my-app-open"


def test_remove_launcher(app):
    _call(app, "desktop.createLauncher", {"name": "My App", "command": "/usr/bin/app"})
    assert _call(app, "desktop.removeLauncher", {"name": "My App"})["data"] is True


# --- validation at the plugin boundary --------------------------------------------

@pytest.mark.parametrize("bad", [None, "", "   ", 42])
def test_bad_name_is_invalid_params(app, bad):
    for method in ("desktop.createEntry", "desktop.entryExists", "desktop.removeEntry"):
        res = _call(app, method, {"name": bad, "command": "/usr/bin/app"})
        assert res["ok"] is False, (method, bad, res)
        assert res["error"]["code"] == "INVALID_PARAMS", res["error"]
        assert "name" in res["error"]["message"], res["error"]


def test_missing_command_is_invalid_params(app):
    res = _call(app, "desktop.createEntry", {"name": "My App"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "command" in res["error"]["message"], res["error"]


def test_bad_icon_type_is_invalid_params(app):
    res = _call(app, "desktop.createEntry",
                {"name": "My App", "command": "/usr/bin/app", "icon": ["list"]})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "icon" in res["error"]["message"], res["error"]


def test_bad_comment_type_is_invalid_params(app):
    res = _call(app, "desktop.createEntry",
                {"name": "My App", "command": "/usr/bin/app", "comment": 42})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "comment" in res["error"]["message"], res["error"]


def test_bad_identifier_type_is_invalid_params(app):
    res = _call(app, "desktop.createEntry",
                {"name": "My App", "command": "/usr/bin/app", "identifier": 7})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "identifier" in res["error"]["message"], res["error"]


def test_path_traversal_name_is_refused_by_the_underlying_guard(app):
    """0.2.2/0.2.22's name validation still fires at the integration layer."""
    res = _call(app, "desktop.createEntry", {"name": "../evil", "command": "/usr/bin/app"})
    assert res["ok"] is False, res
    assert res["error"]["code"] in ("INVALID_PARAMS", "INTERNAL_ERROR"), res["error"]


# --- gating -----------------------------------------------------------------------

def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[DesktopEntryPlugin()], core_api=[])
    res = app.bridge.call("desktop.entryExists", {"name": "My App"})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings):
    app = Application(settings, plugins=[DesktopEntryPlugin()], core_api=["desktop"])
    assert app.bridge.call("desktop.entryExists", {"name": "My App"})["ok"] is True


def test_per_window_narrowing_hides_the_plugin(settings):
    app = Application(settings, plugins=[DesktopEntryPlugin()])
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("desktop.entryExists", {"name": "My App"}, window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("desktop.entryExists", {"name": "My App"}, window="main")["ok"] is True


def test_plugin_exposes_all_commands(settings):
    app = Application(settings, plugins=[DesktopEntryPlugin()])
    assert "desktop" in app.plugin_names
    assert {
        "desktop.createEntry", "desktop.removeEntry", "desktop.entryExists",
        "desktop.createLauncher", "desktop.removeLauncher",
        "desktop.launcherName", "desktop.launcherPath",
    } <= set(app.bridge.methods)