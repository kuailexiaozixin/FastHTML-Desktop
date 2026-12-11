"""0.2.43 — the plugin/extension system (Tauri plugin-system parity).

Before 0.2.43 FastHTML-Desktop had NO extension point: every RPC surface was a
literal in Application._register_core_api's dict, so
  * adding a capability meant editing the framework;
  * the 0.2.41 capability gate could only describe BUILT-IN groups;
  * lifecycle work was hardcoded to a single _on_shown callback.

0.2.43 adds `Application(plugins=[...])`: each plugin owns a namespace
(becoming both its RPC prefix AND its capability group — so it is gated for
free, no extra wiring) and contributes commands + lifecycle hooks.

Each test is a mutation check: revert the 0.2.43 changes in application.py /
plugin.py and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Plugin
from fasthtml_desktop.application import Application
from fasthtml_desktop.plugin import collect_commands, validate_plugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Plug"\nslug="plug"\nversion="1.0.0"\n'
        'identifier="com.x.plug"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def _plug(name="tray", cmds=None):
    class _P(Plugin):
        pass
    _P.name = name
    _P.commands = lambda self: cmds or {"toggle": lambda: "toggled"}
    return _P()


# --- namespacing -------------------------------------------------------------

def test_plugin_commands_are_namespaced(settings):
    app = Application(settings, plugins=[_plug("tray")])
    assert "tray.toggle" in dict(app.bridge.methods)
    assert app.bridge.call("tray.toggle")["data"] == "toggled"


def test_plugin_namespace_is_a_capability_group(settings):
    """A plugin is gated by the SAME mechanism as the core API (0.2.41)."""
    gated = Application(settings, plugins=[_plug("tray")], core_api=[])
    assert "tray.toggle" not in dict(gated.bridge.methods)
    assert gated.bridge.call("tray.toggle")["error"]["code"] == "METHOD_NOT_FOUND"
    open_ = Application(settings, plugins=[_plug("tray")], core_api=["tray"])
    assert "tray.toggle" in dict(open_.bridge.methods)
    # core groups are off in both cases above
    assert "storage.get" not in dict(open_.bridge.methods)


def test_multiple_plugins_namespaced_apart(settings):
    a = _plug("alpha", {"go": lambda: "a"})
    b = _plug("beta", {"go": lambda: "b"})
    app = Application(settings, plugins=[a, b])
    assert app.bridge.call("alpha.go")["data"] == "a"
    assert app.bridge.call("beta.go")["data"] == "b"


# --- lifecycle ----------------------------------------------------------------

def test_plugins_receives_startup_event(settings):
    events = []

    class _P(Plugin):
        name = "hook"
        def setup(self, app):
            events.append("setup")
        def on_event(self, event, *args):
            events.append(event)
        def commands(self):
            return {}

    app = Application(settings, plugins=[_P()])
    assert events == ["setup", "startup"], events


def test_plugin_setup_gets_the_application(settings):
    got = {}

    class _P(Plugin):
        name = "wired"
        def setup(self, app):
            got["app"] = app

    app = Application(settings, plugins=[_P()])
    assert got["app"] is app


def test_a_failing_plugin_event_does_not_crash(settings):
    """A plugin exception in on_event must not propagate (GUI-loop safety)."""
    class _P(Plugin):
        name = "boom"
        def on_event(self, event, *args):
            raise RuntimeError("plugin bug")
        def commands(self):
            return {}

    app = Application(settings, plugins=[_P()])      # construction's startup fires it
    assert app.bridge is not None


# --- validation -----------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    {"__name__": "X", "name": "Tray"},          # uppercase
    {"__name__": "X", "name": "a.b"},            # dotted
    {"__name__": "X", "name": "9tray"},          # starts with digit
    {"__name__": "X", "name": ""},               # empty
    {"__name__": "X"},                           # no name
])
def test_bad_plugin_names_rejected(settings, bad):
    p = Plugin()
    p.name = bad.get("name", "")
    with pytest.raises(ValueError, match="插件名|非空"):
        validate_plugin(p)


def test_duplicate_namespace_rejected(settings):
    with pytest.raises(ValueError, match="重复"):
        Application(settings, plugins=[_plug("tray"), _plug("tray")])


def test_plugin_name_clashing_with_core_group_rejected(settings):
    """A plugin cannot squat a core group's namespace."""
    with pytest.raises(ValueError, match="同名"):
        Application(settings, plugins=[_plug("system")])


def test_dotted_command_name_rejected(settings):
    p = _plug("tray", {"a.b": lambda: None})
    with pytest.raises(ValueError, match="不含点"):
        collect_commands(p)


def test_non_callable_command_rejected(settings):
    p = _plug("tray", {"go": "not callable"})
    with pytest.raises(ValueError, match="可调用"):
        collect_commands(p)


def test_commands_must_be_a_mapping(settings):
    p = _plug("tray")
    class _P(Plugin):
        name = "tray"
        def commands(self):
            return ["toggle"]          # a list, not a mapping
    with pytest.raises(ValueError, match="映射"):
        collect_commands(_P())


# --- read-only views ------------------------------------------------------------

def test_read_only_plugin_views(settings):
    app = Application(settings, plugins=[_plug("alpha"), _plug("beta")])
    assert app.plugin_names == ("alpha", "beta")
    assert len(app.plugins) == 2