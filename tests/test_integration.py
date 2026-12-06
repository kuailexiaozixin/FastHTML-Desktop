"""Full-stack INTEGRATION test — real modules cooperating, no core mocks.

Chain: forge new (scaffold) -> Settings.load -> create_application (imports the
real business module) -> Bridge RPC (business + system + storage) -> FastHTML UI
+ mounted FastAPI /api (TestClient) -> FastMCP role-filtered tools -> event emit
-> real uvicorn background server over a real TCP socket.

This complements the unit tests: it walks the exact path a scaffolded app takes.
"""
from __future__ import annotations

import asyncio
import os
import socket
import sys
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fasthtml_desktop import create_application
from fasthtml_desktop.commands.new import run as new_project
from fasthtml_desktop.server import start_background
from fasthtml_desktop.settings import Settings


@pytest.fixture
def app_project(tmp_path, monkeypatch):
    """Build a real scaffolded project and load it exactly as run_project would."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    project = new_project("Integration Demo", str(tmp_path))
    settings = Settings.load(project / "forge.toml")
    # create_application inserts project root into sys.path and imports api.api.
    # Clean that module between tests to avoid cross-test cache collisions.
    for key in [k for k in sys.modules if k == "api" or k.startswith("api.")]:
        del sys.modules[key]
    application = create_application(settings)
    return application, project


def _tool_names(server):
    result = asyncio.run(server.list_tools())
    return sorted(t.name if hasattr(t, "name") else t["name"] for t in result)


class _FakeWindow:
    def __init__(self):
        self.scripts: list[str] = []

    def evaluate_js(self, code: str) -> None:
        self.scripts.append(code)


def test_integration_scaffold_to_business_rpc(app_project):
    """forge new -> create_application -> the scaffolded @api_method is callable."""
    application, project = app_project
    assert "user.greet" in application.bridge.methods
    out = application.bridge.call("user.greet", {"name": "联调"})
    assert out["ok"] is True
    assert "联调" in out["data"]["message"]
    assert out["requestId"]  # RPC envelope carries a request id


def test_integration_system_storage_and_error_codes(app_project):
    """Built-in system/storage RPCs + stable error codes work end-to-end."""
    application, _ = app_project
    assert application.bridge.call("system.getAppInfo")["data"]["name"] == "Integration Demo"
    assert application.bridge.call("storage.set", {"key": "k", "value": {"n": 7}})["ok"] is True
    assert application.bridge.call("storage.get", {"key": "k"})["data"] == {"n": 7}
    bad = application.bridge.call("does.not.exist")
    assert bad["ok"] is False and bad["error"]["code"] == "METHOD_NOT_FOUND"


def test_integration_fasthtml_ui_and_fastapi_api_coexist(app_project):
    """One ASGI app serves SSR UI + framework health (root) and JSON API (/api)."""
    application, _ = app_project
    client = TestClient(application.build_asgi())
    assert client.get("/__forge/health").status_code == 200
    assert client.get("/__forge/version").json()["framework"] == "fasthtml_desktop"
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200
    assert client.get("/api/docs").status_code == 200


def test_integration_business_rpc_exposed_to_mcp_with_role_filter(app_project):
    """The scaffolded business method reaches FastMCP, filtered by role."""
    application, _ = app_project
    deployer = _tool_names(application.mcp_server(role="deployer"))
    auditor = _tool_names(application.mcp_server(role="auditor"))
    assert "user_greet" in deployer          # business @api_method -> MCP tool
    assert "read_file" in deployer            # vendored built-in tool
    assert "user_greet" not in auditor        # deployer-only business method filtered
    assert "write_file" not in auditor        # auditor is read-only


def test_integration_event_emission_reaches_window(app_project):
    """A bridge event is dispatched to the WebView via the injected JS hook."""
    application, _ = app_project
    window = _FakeWindow()
    application.bridge.set_window(window)
    application.bridge.emit("applicationUpdate.progress", {"pct": 50})
    assert len(window.scripts) == 1
    assert "applicationUpdate.progress" in window.scripts[0]
    assert "__forgeDispatch" in window.scripts[0]


def test_integration_real_uvicorn_socket(app_project):
    """A real background uvicorn thread serves the health endpoint over TCP."""
    application, _ = app_project
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    health_url = f"http://127.0.0.1:{port}/__forge/health"
    thread = start_background(application.build_asgi(), port=port, health_url=health_url)
    assert thread.is_alive()
    with urllib.request.urlopen(health_url, timeout=3) as resp:
        assert resp.status == 200
