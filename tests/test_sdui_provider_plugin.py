"""0.2.64 — SDUI providers unify with the plugin protocol.

Before 0.2.64 the SDUI provider registry was a parallel registration shape
(bare async callables) with its own validation. This round unifies it:
a ``SduiProviderPlugin`` (a Plugin subclass with an async ``provide()``) can be
registered through the same registry, validated by ``validate_plugin``, and —
importantly — a single plugin object can contribute BOTH an SDUI provider AND
RPC commands (composition), which is the real Tauri pattern.

Backwards compatible: a bare async callable still registers exactly as before.

Each test is a mutation check: revert the 0.2.64 change in sdui.py / plugin.py
and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugin import SduiProviderPlugin
from fasthtml_desktop.settings import Settings
from fasthtml_desktop.sdui import (
    get_sdui_provider,
    list_sdui_providers,
    register_sdui_provider,
)


@pytest.fixture(autouse=True)
def clean_registry():
    """Snapshot/restore the module-global SDUI registry."""
    import fasthtml_desktop.sdui as sdui
    saved = dict(sdui._SDUI_PROVIDERS)
    sdui._SDUI_PROVIDERS.clear()
    yield
    sdui._SDUI_PROVIDERS.clear()
    sdui._SDUI_PROVIDERS.update(saved)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="SD"\nslug="sdt"\nversion="1.0.0"\n'
        'identifier="com.x.sdt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class Dashboard(SduiProviderPlugin):
    name = "dashboard"

    async def provide(self):
        return {"type": "column", "props": {"children": []}}, {"count": 0}

    def commands(self):
        return {"refresh": lambda: "refreshed"}


# --- the plugin path -------------------------------------------------------------

def test_a_provider_plugin_registers_and_resolves():
    register_sdui_provider("dashboard", Dashboard())
    assert "dashboard" in list_sdui_providers()
    provider = get_sdui_provider("dashboard")
    assert provider is not None
    import asyncio
    tree, state = asyncio.run(provider())
    assert tree["type"] == "column" and state == {"count": 0}, tree


def test_the_same_plugin_also_contributes_rpc_commands(settings):
    """Composition: one object, two surfaces (0.2.43's promise, applied to SDUI)."""
    register_sdui_provider("dashboard", Dashboard())
    app = Application(settings, plugins=[Dashboard()])
    assert "dashboard.refresh" in app.bridge.methods
    assert app.bridge.call("dashboard.refresh")["data"] == "refreshed"


def test_name_mismatch_is_refused():
    """A plugin cannot silently register under a name it does not declare."""
    class Other(SduiProviderPlugin):
        name = "other"
        async def provide(self):
            return {}, {}

    with pytest.raises(ValueError, match="不一致"):
        register_sdui_provider("dashboard", Other())


def test_a_plugin_without_provide_is_refused():
    class Bare(SduiProviderPlugin):
        name = "bare"

    with pytest.raises(ValueError, match="provide"):
        register_sdui_provider("bare", Bare())


def test_a_non_async_provide_is_refused():
    class Sync(SduiProviderPlugin):
        name = "syncp"

        def provide(self):   # not async
            return {}, {}

    with pytest.raises(ValueError, match="async"):
        register_sdui_provider("syncp", Sync())


def test_a_bad_slug_plugin_name_is_refused_by_plugin_validation():
    class Bad(SduiProviderPlugin):
        name = "Bad Name"     # uppercase start + space -> plugin rules reject
        async def provide(self):
            return {}, {}

    with pytest.raises(ValueError):
        register_sdui_provider("Bad Name", Bad())


def test_a_duplicate_provider_plugin_is_refused():
    register_sdui_provider("dashboard", Dashboard())
    with pytest.raises(ValueError, match="已注册"):
        register_sdui_provider("dashboard", Dashboard())


# --- backward compatibility ------------------------------------------------------

def test_bare_async_callable_still_registers():
    async def _provider():
        return {"type": "text", "props": {}}, {}

    register_sdui_provider("bare", _provider)
    assert "bare" in list_sdui_providers()
    assert get_sdui_provider("bare") is _provider


def test_a_not_async_bare_callable_is_still_refused():
    def _sync():
        return {}, {}

    with pytest.raises(ValueError, match="async"):
        register_sdui_provider("syncb", _sync)


# --- the base class itself ---------------------------------------------------------

def test_base_provide_raises_actionably():
    plugin = SduiProviderPlugin()
    object.__setattr__(plugin, "name", "base")
    if True:
        import asyncio
        with pytest.raises(NotImplementedError, match="provide"):
            asyncio.run(plugin.provide())


def test_provider_plugin_is_a_plugin():
    from fasthtml_desktop import Plugin
    assert issubclass(SduiProviderPlugin, Plugin)


def test_registered_provider_is_callable_and_drives(settings):
    """The full path: register via plugin, resolve, await, get a tree."""
    register_sdui_provider("dashboard", Dashboard())
    import asyncio
    tree, state = asyncio.run(get_sdui_provider("dashboard")())
    assert tree["type"] == "column"