"""Combination tests — verify 2-3 modules cooperate correctly at their seams.

Unit tests check one module; integration checks the whole app. Combination tests
fill the gap: pairwise/triple module interactions where wiring bugs hide.
"""
from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fasthtml_desktop.application import Application
from fasthtml_desktop.bridge import Bridge, api_method
from fasthtml_desktop.mcp.server import build_mcp_server
from fasthtml_desktop.server import build_asgi_app
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Combo"\nslug="combo"\nversion="1.0.0"\n'
        'identifier="com.x.combo"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


# --- Combination 1: Bridge + Storage + SystemService (RPC realization) ---------

def test_combination_bridge_storage_system(settings):
    """An Application combines bridge+storage+system into one RPC surface."""
    app = Application(settings)
    assert app.bridge.call("storage.set", {"key": "combo", "value": 7})["ok"]
    assert app.bridge.call("storage.get", {"key": "combo"})["data"] == 7
    info = app.bridge.call("system.getAppInfo")
    assert info["ok"] and "Combo" in str(info["data"])


# --- Combination 2: FastHTML + FastAPI + Bridge (three-stack coexistence) ------

def test_combination_fasthtml_fastapi_bridge(settings):
    """FastHTML UI, FastAPI /api and the RPC bridge share one ASGI process."""
    app = Application(settings)
    asgi = app.build_asgi()

    # Register a business method on the same bridge the ASGI app was built with.
    class Api:
        @api_method("combo.echo")
        def echo(self, x: str = "") -> str:
            return x

    app.register_api(Api)
    assert app.bridge.call("combo.echo", {"x": "hi"})["data"] == "hi"

    client = TestClient(asgi)
    assert client.get("/__forge/health").status_code == 200  # FastHTML root
    assert client.get("/api/openapi.json").status_code == 200  # FastAPI mounted


# --- Combination 3: Application + MCP server (bridge methods -> MCP tools) -----

def test_combination_application_methods_to_mcp(settings):
    """@api_method registered on Application appear as MCP tools, role-filtered."""
    app = Application(settings)

    class Api:
        @api_method("biz.secret")
        def secret(self):
            return "s"

    app.register_api(Api)
    srv = build_mcp_server(settings, app.bridge.methods, role="deployer")
    names = [t.name for t in asyncio.run(srv.list_tools())]
    assert "biz_secret" in names
    auditor = build_mcp_server(settings, app.bridge.methods, role="auditor")
    auditor_names = [t.name for t in asyncio.run(auditor.list_tools())]
    assert "biz_secret" not in auditor_names  # business method filtered for auditor


# --- Combination 4: InstanceLock + Application lifecycle ----------------------

def test_combination_lock_and_application(settings):
    """Application owns an InstanceLock at its app-data path."""
    app = Application(settings)
    assert app.instance_lock.path.parent == settings.app_data_dir
    app.instance_lock.acquire()
    with pytest.raises(Exception):
        Application(settings).instance_lock.acquire()  # second lock on same path
    app.instance_lock.release()
