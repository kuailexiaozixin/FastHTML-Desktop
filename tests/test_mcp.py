"""MCP tool exposure contract (Prove-It: **kwargs rejected by FastMCP 4.x)."""

import asyncio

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


def test_tools_register_with_typed_signatures(settings):
    def greet(name: str = "world") -> str:
        return f"hi {name}"

    srv = build_mcp_server(settings, {"greet": greet}, role="deployer")
    tools = asyncio.run(srv.list_tools())
    assert "greet" in [t.name for t in tools]


def test_deployer_sees_all_methods(settings):
    methods = {"system.info": lambda: "i", "storage.get": lambda: "g"}
    srv = build_mcp_server(settings, methods, role="deployer")
    tools = asyncio.run(srv.list_tools())
    assert {"system_info", "storage_get"} <= {t.name for t in tools}


def test_auditor_sees_only_allowed_methods(settings):
    # auditor allows read_file etc. from wesktop ROLES — none of these RPC names,
    # so nothing is exposed (least privilege). Deployer (everything) sees all.
    methods = {"read_file": lambda: "r", "write_file": lambda: "w"}
    srv = build_mcp_server(settings, methods, role="auditor")
    tools = asyncio.run(srv.list_tools())
    names = {t.name for t in tools}
    assert "read_file" in names
    assert "write_file" not in names
