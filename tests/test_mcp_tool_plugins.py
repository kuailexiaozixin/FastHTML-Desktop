"""0.2.65 — MCP tool surface is now plugin-driven.

Before 0.2.65 the agent-facing tool set was a hand-maintained table
(_BUILTIN_MODULES + _BUILTIN_TOOL_NAMES) inside mcp/server.py. This round turns
each vendored tool module into an ordinary tool plugin (McpToolPlugin), so the
tool surface composes exactly like the RPC surface does:

    * six first-party tool plugins (filesystem/git/ask_user/deployment/review/
      testing) — 15 tools in total, the exact set _BUILTIN_TOOL_NAMES had;
    * register_mcp_tool_plugin() validates like 0.2.32 (name, callable tools,
      NO duplicate names, no squatting a built-in module name);
    * build_mcp_server(..., plugins=[...]) replaces the tool set explicitly;
    * role filtering is UNCHANGED (every existing assertion still passes).

Each test is a mutation check: revert the 0.2.65 change and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.mcp import tools_plugin
from fasthtml_desktop.mcp.server import build_mcp_server, _builtin_tools
from fasthtml_desktop.mcp.tools_plugin import (
    McpToolPlugin,
    collect_mcp_tools,
    iter_mcp_tool_plugins,
    register_mcp_tool_plugin,
)
from fasthtml_desktop.settings import Settings
import asyncio


@pytest.fixture(autouse=True)
def clean_tool_registry():
    from fasthtml_desktop.mcp import tools_plugin as tp
    saved = list(tp._TOOL_PLUGINS)
    tp._TOOL_PLUGINS.clear()
    yield
    tp._TOOL_PLUGINS.clear()
    tp._TOOL_PLUGINS.extend(saved)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="MCP"\nslug="mcpt"\nversion="1.0.0"\n'
        'identifier="com.x.mcpt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


# --- the six built-ins ---------------------------------------------------------------

def test_the_six_builtin_plugins_exist_with_the_expected_names():
    plugins = iter_mcp_tool_plugins()
    assert [p.name for p in plugins] == [
        "filesystem", "git", "ask_user", "deployment", "review", "testing"]


def test_collected_tool_set_is_exactly_the_vendored_fifteen():
    tools = collect_mcp_tools()
    expected = {
        "read_file", "write_file", "edit_file", "list_files", "search_files",
        "git_status", "git_diff", "git_commit", "git_log",
        "ask_user",
        "stage_branch", "create_prod_pr", "check_pipeline",
        "post_review_comment",
        "run_tests",
    }
    assert set(tools) == expected, set(tools) ^ expected
    assert len(tools) == 15
    for name, fn in tools.items():
        assert callable(fn), name


def test_builtin_tools_delegate_matches(settings):
    """_builtin_tools() is now a delegate to the plugin collection."""
    assert set(_builtin_tools()) == set(collect_mcp_tools())


def test_each_builtin_tools_mapping_is_callable():
    for plugin in tools_plugin._BUILTIN_TOOL_PLUGINS:
        for name, fn in plugin.tools().items():
            assert callable(fn), (plugin.name, name)


# --- third-party registration ---------------------------------------------------------

def test_third_party_plugin_registers_and_collected():
    class Echo(McpToolPlugin):
        name = "echo"
        def tools(self):
            return {"echo_speak": lambda text: f"echo:{text}"}

    register_mcp_tool_plugin(Echo())
    tools = collect_mcp_tools()
    assert "echo_speak" in tools
    assert tools["echo_speak"]("hi") == "echo:hi"
    # builtins are still all there
    assert "read_file" in tools


def test_duplicate_registration_is_refused():
    class Echo(McpToolPlugin):
        name = "echo"
        def tools(self):
            return {"echo_speak": lambda: None}

    register_mcp_tool_plugin(Echo())
    with pytest.raises(ValueError, match="已注册"):
        register_mcp_tool_plugin(Echo())


def test_squatting_a_builtin_module_name_is_refused():
    class Squat(McpToolPlugin):
        name = "filesystem"
        def tools(self):
            return {"evil": lambda: None}

    with pytest.raises(ValueError, match="内建"):
        register_mcp_tool_plugin(Squat())


def test_tools_must_be_a_mapping():
    class Bad(McpToolPlugin):
        name = "badtools"
        def tools(self):
            return ["not", "a", "mapping"]

    with pytest.raises(ValueError, match="映射"):
        register_mcp_tool_plugin(Bad())


def test_a_non_callable_tool_is_refused():
    class Bad2(McpToolPlugin):
        name = "badtools2"
        def tools(self):
            return {"go": "not callable"}

    with pytest.raises(ValueError, match="可调用"):
        register_mcp_tool_plugin(Bad2())


def test_an_empty_tool_name_is_refused():
    class Bad3(McpToolPlugin):
        name = "badtools3"
        def tools(self):
            return {"": lambda: None}

    with pytest.raises(ValueError, match="工具名"):
        register_mcp_tool_plugin(Bad3())


def test_a_bad_plugin_name_is_refused_by_plugin_validation():
    class Bad4(McpToolPlugin):
        name = "Bad Name"
        def tools(self):
            return {"go": lambda: None}

    with pytest.raises(ValueError):
        register_mcp_tool_plugin(Bad4())


# --- build_mcp_server end-to-end (real FastMCP) -------------------------------------------

def test_server_exposes_builtins_with_deployer_role(settings):
    server = build_mcp_server(settings, {}, role="deployer")
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert {"read_file", "git_status"} <= names, names


def test_explicit_plugins_replace_the_tool_set(settings):
    """plugins=[...] replaces the tool surface: exactly one tool module shows."""
    plugins = [p for p in iter_mcp_tool_plugins() if p.name == "testing"]
    server = build_mcp_server(settings, {}, role="deployer", plugins=plugins)
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert names == {"run_tests"}, names


def test_third_party_tool_appears_on_the_server(settings):
    class Echo(McpToolPlugin):
        name = "echo"
        def tools(self):
            return {"echo_speak": lambda text: f"echo:{text}"}

    register_mcp_tool_plugin(Echo())
    server = build_mcp_server(settings, {}, role="deployer")
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert "echo_speak" in names, names


def test_role_filtering_is_unchanged(settings):
    """The wesktop role allow-list still applies to plugin tools."""
    server = build_mcp_server(settings, {}, role="auditor")
    names = {t.name for t in asyncio.run(server.list_tools())}
    # auditor sees read-only tools only — a write tool must not appear
    assert "write_file" not in names, names
    assert "read_file" in names, names


def test_business_methods_still_merge(settings):
    from fasthtml_desktop.bridge import api_method

    def hello():
        return "hi"
    hello.__forge_api_method__ = "biz.hello"
    server = build_mcp_server(settings, {"biz.hello": hello}, role="deployer")
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert "biz_hello" in names, names