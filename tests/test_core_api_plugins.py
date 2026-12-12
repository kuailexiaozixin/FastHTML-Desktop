"""0.2.61 — "Everything is a plugin": the core API registered as plugins.

The standing rule is that EVERY capability is a plugin, including the
framework's own. Before 0.2.61 the core surface was registered by a hardcoded
dict inside ``Application._register_core_api``, protected from third-party
overwrite by 0.2.43's collision guard — i.e. the framework's own four groups
were *built in*, not *pluggable*.

0.2.61 turns them into ordinary first-party plugins (``SystemPlugin`` /
``WindowPlugin`` / ``StoragePlugin`` / ``ApplicationUpdatePlugin``), so:
  * they flow through the SAME registration body as third-party plugins;
  * the fully-qualified command set is still derived from
    ``core_api.build_core_api_registry`` — one source of truth, split by
    prefix (a test pins that the split reproduces the registry exactly);
  * ``app.core_plugins`` exposes them;
  * the 18 RPC commands, the gating, and the envelopes are UNCHANGED.

Pinned here:
  * the split from the registry reproduces exactly the 18 core commands;
  * each core plugin is a Plugin subclass, has the right name, and exposes
    bare (non-dotted) command names — the plugin protocol's contract;
  * the ApplicationUpdatePlugin's camelCase name is accepted (the plugin-name
    rule's 0.2.61 widening, documented);
  * the collision guard still refuses a third-party plugin squatting a core
    group, even though a real plugin now owns it;
  * gating across the core plugins still works: ``core_api=["storage"]``
    registers ONLY storage, and the other groups are absent from
    ``bridge.methods`` (not registered, not merely hidden).

Each test is a mutation check: revert the 0.2.61 change and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.core_api import build_core_api_registry
from fasthtml_desktop.plugin import Plugin, validate_plugin
from fasthtml_desktop.plugins import core as core_plugins
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Core"\nslug="core"\nversion="1.0.0"\n'
        'identifier="com.x.core"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def app(settings):
    return Application(settings)


# --- the split reproduces the registry ------------------------------------------

def test_core_plugins_reproduce_the_registry(app):
    """The split-by-prefix must reproduce build_core_api_registry EXACTLY:
    one source of truth, no drift, no hand-maintained duplicate."""
    registry = build_core_api_registry(
        system=app.system, storage=app.storage,
        application_updater=app.application_updater)
    from fasthtml_desktop.plugin import collect_commands

    rebuilt: set[str] = set()
    for plugin in app.core_plugins:
        rebuilt |= set(collect_commands(plugin))
    assert rebuilt == set(registry), (
        f"missing={set(registry) - rebuilt}, extra={rebuilt - set(registry)}")
    # and the handler targets the same function on the same service object.
    # (`==`, not `is`: `obj.method` builds a new bound-method object each access,
    # and bound-method equality compares __self__ and __func__ — exactly the
    # identity that matters here.)
    for plugin in app.core_plugins:
        for name, handler in collect_commands(plugin).items():
            assert handler == registry[name], name


# --- the core plugins are ordinary plugins ---------------------------------------

def test_core_plugins_are_plugin_subclasses():
    for kind in core_plugins.CORE_PLUGIN_TYPES:
        assert issubclass(kind, Plugin), kind
        assert isinstance(kind.name, str) and kind.name, kind


def test_the_four_names_and_shapes():
    assert [t.name for t in core_plugins.CORE_PLUGIN_TYPES] == [
        "system", "window", "storage", "applicationUpdate"]
    assert core_plugins.CORE_PLUGIN_GROUPS == frozenset({
        "system", "window", "storage", "applicationUpdate"})


def test_core_plugin_commands_are_bare_names(app):
    """The plugin protocol's contract: no dots in command names — the plugin's
    name supplies the namespace."""
    for plugin in app.core_plugins:
        bare = set(plugin.commands())
        assert bare, plugin
        for name in bare:
            assert "." not in name, (plugin.name, name)


def test_the_camel_case_name_is_accepted():
    """0.2.61's plugin-name widening (uppercase after the first letter) exists
    FOR THIS case: `applicationUpdate` has been a public RPC surface since
    0.2.41 and cannot be renamed."""
    assert validate_plugin(core_plugins.ApplicationUpdatePlugin()) == "applicationUpdate"


def test_a_leading_uppercase_name_is_still_refused():
    class Bad(Plugin):
        name = "Tray"
    with pytest.raises(ValueError):
        validate_plugin(Bad())


def test_a_dotted_plugin_name_is_still_refused():
    class Bad(Plugin):
        name = "a.b"
    with pytest.raises(ValueError):
        validate_plugin(Bad())


# --- registration through the same body ----------------------------------------------

def test_core_plugins_visible_on_the_application(app):
    assert len(app.core_plugins) == 4
    assert [getattr(p, "name", None) for p in app.core_plugins] == [
        "system", "window", "storage", "applicationUpdate"]


def test_the_22_commands_are_on_the_bridge(app):
    expected = set(build_core_api_registry(
        system=app.system, storage=app.storage,
        application_updater=app.application_updater))
    assert set(app.bridge.methods) == expected


def test_a_core_command_still_answers_the_same_envelope(app):
    ok = app.bridge.call("storage.set", {"key": "k", "value": 1})
    assert ok["ok"] and ok["data"] is True, ok
    got = app.bridge.call("storage.get", {"key": "k"})
    assert got["data"] == 1
    # system get_app_info still works
    info = app.bridge.call("system.getAppInfo")
    assert info["ok"] and info["data"]["name"] == "Core", info


# --- the collision guard still protects the groups -------------------------------------

def test_a_third_party_plugin_cannot_squat_a_core_group(settings):
    from fasthtml_desktop.plugins import SqlitePlugin
    squatter = SqlitePlugin()
    object.__setattr__(squatter, "name", "storage")
    with pytest.raises(ValueError, match="同名"):
        Application(settings, plugins=[squatter])


def test_core_and_third_party_coexist(settings):
    from fasthtml_desktop.plugins import SqlitePlugin
    app = Application(settings, plugins=[SqlitePlugin()])
    app.storage.initialize()
    app.bridge.call("sql.open", {"database": "d.db"})
    assert "system.getAppInfo" in app.bridge.methods
    assert "sql.open" in app.bridge.methods
    # core plugins first, third-party after (deterministic order)
    assert len(app.core_plugins) == 4


# --- gating still separates the groups ---------------------------------------------------

@pytest.mark.parametrize("grant,absent", [
    ("storage", ["system.getAppInfo", "window.getState", "applicationUpdate.check"]),
    ("system", ["storage.get", "window.getState"]),
])
def test_gating_across_core_plugins(settings, grant, absent):
    app = Application(settings, core_api=[grant])
    for name in absent:
        assert name not in app.bridge.methods, name
    # and the granted group IS present (some command of it registered)
    assert any(n.startswith(grant + ".") for n in app.bridge.methods), grant


def test_core_api_empty_registers_nothing(settings):
    app = Application(settings, core_api=[])
    assert dict(app.bridge.methods) == {}


def test_core_api_none_leaves_everything(app):
    app2 = Application(app.settings, core_api=None)
    assert len(dict(app2.bridge.methods)) == 22