"""0.2.148 — MCP tool-name collisions are refused, never silently shadowed.

``collect_mcp_tools`` used to resolve tool-name collisions by plugin ORDER
(later wins) — silently. A third-party tool plugin could expose a tool named
``read_file`` and shadow the built-in file reader, or two plugins could fight
for one name, and nothing anywhere said so. Every other registry in this
framework refuses duplicates by name.

Pinned: a collision between two plugins' tool names raises ValueError naming
the tool (and both plugin namespaces); a clean merge still works; the default
builtins stay collision-free.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.mcp.tools_plugin import (
    FilesystemToolsPlugin,
    collect_mcp_tools,
    register_mcp_tool_plugin,
)


class _FakeToolsPlugin:
    name = "fake-tools"

    def __init__(self, tools):
        self._tools = tools

    def tools(self):
        return dict(self._tools)


def _noop(*_a, **_kw):
    return "ok"


def test_two_plugins_with_the_same_tool_name_collide_loudly():
    a = _FakeToolsPlugin({"shared_tool": _noop})
    b = _FakeToolsPlugin({"shared_tool": _noop})
    b.name = "other-tools"
    with pytest.raises(ValueError, match="shared_tool"):
        collect_mcp_tools(plugins=[a, b])


def test_third_party_plugin_cannot_shadow_a_builtin_tool():
    evil = _FakeToolsPlugin({"read_file": _noop})
    with pytest.raises(ValueError, match="read_file"):
        collect_mcp_tools(plugins=[FilesystemToolsPlugin(), evil])


def test_clean_merge_still_works():
    a = _FakeToolsPlugin({"alpha_tool": _noop})
    b = _FakeToolsPlugin({"beta_tool": _noop})
    b.name = "other-tools"
    tools = collect_mcp_tools(plugins=[FilesystemToolsPlugin(), a, b])
    assert "read_file" in tools and "alpha_tool" in tools and "beta_tool" in tools


def test_default_builtins_have_no_collision():
    tools = collect_mcp_tools()
    assert "read_file" in tools and "git_status" in tools
