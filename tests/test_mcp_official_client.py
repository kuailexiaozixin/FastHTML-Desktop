"""fastmcp skill alignment: use the OFFICIAL in-memory Client(transport=mcp)
instead of calling server.list_tools()/call_tool() directly. This exercises the
real FastMCP client protocol (initialization, tool listing, tool calling) with
no subprocess/port — the pattern the fastmcp skill's testing reference recommends.
"""
from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

import pytest
from fastmcp import Client

from fasthtml_desktop.mcp.server import build_mcp_server
from fasthtml_desktop.settings import Settings


@pytest.fixture
def mcp_server(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="MC"\nslug="mc"\nversion="1.0.0"\n'
        'identifier="com.x.mc"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return build_mcp_server(Settings.load(p), {}, role="deployer"), tmp_path


def test_official_client_lists_and_calls_tools(mcp_server):
    server, tmp_path = mcp_server

    async def _go():
        async with Client(server) as client:  # FastMCPTransport, in-memory
            tools = await client.list_tools()
            names = [t.name for t in tools]
            assert "read_file" in names and "git_status" in names
            (tmp_path / "hello.txt").write_text("hi mcp", encoding="utf-8")
            result = await client.call_tool(
                "read_file", {"worktree": str(tmp_path), "path": "hello.txt"}
            )
            assert "hi mcp" in str(result.content)

    asyncio.run(_go())
