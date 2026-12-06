"""Prove-It: mcp_tools were vendored but NEVER registered into the MCP server.

ROLES whitelists names like read_file/git_status/ask_user, and the mcp_tools
modules implement them, but build_mcp_server() only exposed bridge._methods
(business @api_method) — the 9 vendored tool modules were dead code. This test
pins that built-in tools reach the server and are role-filtered.
"""
import asyncio
import tempfile
from pathlib import Path

import pytest

from fasthtml_desktop.mcp.server import build_mcp_server
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings():
    p = Path(tempfile.gettempdir()) / "mcp_builtin.toml"
    p.write_text(
        '[project]\nname="A"\nslug="a"\nversion="1.0.0"\nidentifier="com.x.a"\n'
        'developer="D"\nformat=6\nwindowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1.0"\njavascriptApi="1.0"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def _names(server):
    return [t.name for t in asyncio.run(server.list_tools())]


def test_deployer_sees_builtin_tools(settings):
    # deployer level=everything -> all built-in tools registered
    srv = build_mcp_server(settings, {}, role="deployer")
    names = _names(srv)
    for tool in ("read_file", "write_file", "git_status", "git_commit", "ask_user",
                 "run_tests", "stage_branch", "post_review_comment"):
        assert tool in names, f"{tool} missing from deployer MCP tools"


def test_auditor_sees_only_readonly_tools(settings):
    srv = build_mcp_server(settings, {}, role="auditor")
    names = _names(srv)
    assert "read_file" in names and "git_status" in names
    assert "write_file" not in names
    assert "git_commit" not in names


def test_business_method_and_builtin_tool_coexist(settings):
    def greet(name: str = "x") -> str:
        return f"hi {name}"
    srv = build_mcp_server(settings, {"biz.greet": greet}, role="deployer")
    names = _names(srv)
    assert "biz_greet" in names       # business @api_method
    assert "read_file" in names       # built-in tool


def test_unknown_role_falls_back_to_least_privilege(settings):
    srv = build_mcp_server(settings, {}, role="no-such-role")
    names = _names(srv)
    assert "write_file" not in names
