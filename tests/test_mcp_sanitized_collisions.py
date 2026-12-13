"""0.2.149 — sanitized MCP tool-name collisions are refused by name.

RPC names sanitize via ``_tool_name`` (non-alphanumeric → ``_``). Two distinct
RPC names can therefore produce the SAME MCP tool name: ``user.greet`` and
``user_greet`` both become ``user_greet``; a business ``git.status`` becomes
``git_status`` — the built-in's name. Registering both handed FastMCP a
duplicate (opaque rejection) or a silent replacement. This pins the framework's
own diagnosable refusal, naming both originals.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.mcp.server import build_mcp_server
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path):
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname = "M"\nslug = "m"\nversion = "1.0.0"\n'
        'identifier = "com.x.m"\ndeveloper = "D"\nformat = 6\n'
        'windowsAppId = "F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi = "1.0"\njavascriptApi = "1.0"\ndataSchema = "1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def _fn(name: str = "x") -> str:
    return name


def test_two_rpcs_sanitizing_to_one_tool_name_collide_loudly(settings):
    methods = {"user.greet": _fn, "user_greet": _fn}
    with pytest.raises(ValueError) as exc:
        build_mcp_server(settings, methods, role="deployer")
    msg = str(exc.value)
    assert "user.greet" in msg and "user_greet" in msg, msg


def test_business_method_cannot_shadow_a_builtin_tool_name(settings):
    # git.status sanitizes to git_status — the built-in's exact tool name.
    methods = {"git.status": _fn}
    with pytest.raises(ValueError) as exc:
        build_mcp_server(settings, methods, role="deployer")
    msg = str(exc.value)
    assert "git.status" in msg and "git_status" in msg, msg


def test_distinct_names_still_build(settings):
    import asyncio

    methods = {"user.greet": _fn, "user.bye": _fn}
    srv = build_mcp_server(settings, methods, role="deployer")
    names = {t.name for t in asyncio.run(srv.list_tools())}
    assert {"user_greet", "user_bye"} <= names, names
