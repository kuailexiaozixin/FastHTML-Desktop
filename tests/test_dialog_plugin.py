"""0.2.78 — the eleventh official plugin: file dialogs as their own capability group.

Before 0.2.78 the three file dialogs lived only inside core `system`
(system.openFileDialog ...): no way to grant exactly the dialog capability,
and no dialog.* face. DialogPlugin gives dialogs their own group while
keeping ONE implementation (SystemService) — system.* aliases stay for
backward compatibility (the 0.2.61 discipline).

Each test is a mutation check: revert the 0.2.78 plugin and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import DialogPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="DL"\nslug="dlt"\nversion="1.0.0"\n'
        'identifier="com.x.dlt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def app(settings, monkeypatch):
    """An app whose SystemService dialog methods are recording fakes.

    The fakes are patched on the CLASS *before* construction, because both
    the system plugin and the dialog plugin capture bound methods at
    registration time — patching the instance afterwards would miss both.

    0.2.113: fake_open takes with_status and returns the status shape when
    asked (the plugin always asks; the system alias asks never).
    """
    from fasthtml_desktop.services.system import SystemService

    calls = {"open": [], "save": [], "dir": []}

    def fake_open(self, file_types=None, directory="", multiple=True, with_status=False):
        calls["open"].append((file_types, directory, multiple, with_status))
        files = ["/picked/a.txt", "/picked/b.txt"]
        if with_status:
            return {"files": files, "cancelled": False}
        return files

    def fake_save(self, filename="", file_types=None, directory=""):
        calls["save"].append((filename, file_types, directory))
        return "/saved/out.txt"

    def fake_dir(self, directory=""):
        calls["dir"].append(directory)
        return "/picked/dir"

    monkeypatch.setattr(SystemService, "open_file_dialog", fake_open)
    monkeypatch.setattr(SystemService, "save_file_dialog", fake_save)
    monkeypatch.setattr(SystemService, "select_directory", fake_dir)
    a = Application(settings, plugins=[DialogPlugin()])
    a._test_calls = calls
    return a


def _call(a, method, params=None):
    return a.bridge.call(method, params)


# --- delegation -------------------------------------------------------------------

def test_open_file_delegates_with_args_passed_through(app):
    # bridge passes params verbatim as Python kwargs (snake_case names)
    res = _call(app, "dialog.openFile",
                {"file_types": [["Images", ["*.png"]]], "directory": "/data", "multiple": False})
    assert res["ok"], res
    # 0.2.113: the plugin face carries the cancel signal alongside the files.
    assert res["data"] == {"files": ["/picked/a.txt", "/picked/b.txt"],
                           "cancelled": False}, res
    assert app._test_calls["open"] == [([["Images", ["*.png"]]], "/data", False, True)]


def test_save_file_delegates(app):
    res = _call(app, "dialog.saveFile",
                {"filename": "out.txt", "directory": "/data"})
    assert res["data"] == "/saved/out.txt", res
    assert app._test_calls["save"] == [("out.txt", None, "/data")]


def test_select_directory_delegates(app):
    res = _call(app, "dialog.selectDirectory", {"directory": "/data"})
    assert res["data"] == "/picked/dir", res
    assert app._test_calls["dir"] == ["/data"]


def test_dialog_and_system_share_one_implementation(app):
    """Both faces call the SAME service method (no re-implementation)."""
    _call(app, "dialog.openFile", {})
    _call(app, "system.openFileDialog", {})
    assert len(app._test_calls["open"]) == 2, app._test_calls


def test_dialog_asks_for_status_the_system_alias_does_not(app):
    """0.2.113: the with_status flag separates the two faces' contracts."""
    _call(app, "dialog.openFile", {})
    _call(app, "system.openFileDialog", {})
    assert [entry[3] for entry in app._test_calls["open"]] == [True, False], \
        app._test_calls["open"]


def test_system_alias_still_returns_a_plain_list(app):
    """Byte compatibility: the historical shape never gains a status wrapper."""
    res = _call(app, "system.openFileDialog", {})
    assert res["data"] == ["/picked/a.txt", "/picked/b.txt"], res


def test_cancelled_dialog_reports_cancelled_true(settings, monkeypatch):
    """A dismissed native dialog reports cancelled: true with no files
    (the signal a list-shaped return could not express)."""
    from fasthtml_desktop.plugins import DialogPlugin
    from fasthtml_desktop.services.system import SystemService

    def fake_open(self, file_types=None, directory="", multiple=True, with_status=False):
        if with_status:
            return {"files": [], "cancelled": True}
        return []

    monkeypatch.setattr(SystemService, "open_file_dialog", fake_open)
    app = Application(settings, plugins=[DialogPlugin()])
    res = _call(app, "dialog.openFile", {})
    assert res["ok"] and res["data"] == {"files": [], "cancelled": True}, res


def test_selected_dialog_reports_cancelled_false_with_files(settings, monkeypatch):
    from fasthtml_desktop.plugins import DialogPlugin
    from fasthtml_desktop.services.system import SystemService

    files = [{"filename": "a.png", "ext": ".png", "dir": "/d", "path": "/d/a.png"}]

    def fake_open(self, file_types=None, directory="", multiple=True, with_status=False):
        return {"files": files, "cancelled": False} if with_status else files

    monkeypatch.setattr(SystemService, "open_file_dialog", fake_open)
    app = Application(settings, plugins=[DialogPlugin()])
    res = _call(app, "dialog.openFile", {"multiple": True})
    assert res["data"] == {"files": files, "cancelled": False}, res


def test_system_aliases_still_exist(app):
    """Backward compatibility: the historical system.* dialog names remain."""
    for name in ("system.openFileDialog", "system.saveFileDialog",
                 "system.selectDirectory"):
        assert name in app.bridge.methods, name


# --- capability -------------------------------------------------------------------

def test_capability_without_a_window_reports_unavailable(settings):
    app = Application(settings, plugins=[DialogPlugin()])
    cap = _call(app, "dialog.capability")
    assert cap["data"] == {"available": False, "backend": ""}, cap


def test_capability_with_a_window_reports_available(settings):
    app = Application(settings, plugins=[DialogPlugin()])
    app.window = object()      # a stand-in window handle
    cap = _call(app, "dialog.capability")
    assert cap["data"] == {"available": True, "backend": "pywebview"}, cap


def test_commands_before_setup_raise_actionably():
    plugin = DialogPlugin()
    with pytest.raises(RuntimeError, match="setup"):
        plugin.commands()


# --- gating: the boundary this plugin exists for ------------------------------------

def test_dialog_group_grants_dialogs_without_system(settings, monkeypatch):
    """core_api=['dialog'] enables dialogs but NOT the rest of system."""
    app = Application(settings, plugins=[DialogPlugin()], core_api=["dialog"])
    assert "dialog.openFile" in app.bridge.methods
    assert "system.getAppInfo" not in app.bridge.methods
    assert "system.openFileDialog" not in app.bridge.methods   # the alias is gated with system
    res = app.bridge.call("system.getAppInfo")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[DialogPlugin()], core_api=[])
    res = app.bridge.call("dialog.openFile", {})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_per_window_narrowing_hides_the_plugin(settings):
    app = Application(settings, plugins=[DialogPlugin()])
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("dialog.capability", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("dialog.capability", window="main")["ok"] is True


def test_plugin_exposes_all_commands(settings):
    app = Application(settings, plugins=[DialogPlugin()])
    assert "dialog" in app.plugin_names
    assert {"dialog.capability", "dialog.openFile", "dialog.saveFile",
            "dialog.selectDirectory"} <= set(app.bridge.methods)


def test_exported_from_plugins_package():
    from fasthtml_desktop.plugins import DialogPlugin as Exported
    assert Exported is DialogPlugin