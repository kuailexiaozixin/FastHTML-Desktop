"""Systematic API contract suite for FastHTML-Desktop.

Covers the public API surfaces as a consumer would use them, with emphasis on
edges NOT covered by the older unit tests:
  - Bridge RPC: every stable error code, request-id echo, param shapes, JSON
    serialization boundary (NaN/inf), U+2028 escaping in emit, async handlers.
  - REST (/api): method status codes (404/405), OpenAPI schema contract.
  - FastHTML root: SSR route + framework endpoints content types.
  - FastMCP tools: REAL call_tool (older tests only listed tools), role filtering.
  - CLI: parser exit codes and handler dispatch.
"""
from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fasthtml_desktop.bridge import Bridge, api_method
from fasthtml_desktop.cli import main, make_parser
from fasthtml_desktop.mcp.server import build_mcp_server
from fasthtml_desktop.server import build_asgi_app
from fasthtml_desktop.settings import Settings


# ---------------------------- helpers ----------------------------------------

@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="API Demo"\nslug="api-demo"\nversion="1.2.3"\n'
        'identifier="com.x.api"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1.0"\njavascriptApi="1.0"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def bridge():
    b = Bridge()

    class Api:
        @api_method("api.echo")
        def echo(self, x=None):
            return x

        @api_method("api.boom")
        def boom(self):
            raise RuntimeError("internal detail must not leak")

        @api_method("api.nan")
        def nan(self):
            return float("nan")

        @api_method("api.inf")
        def inf(self):
            return float("inf")

        @api_method("api.u2028")
        def u2028(self):
            return "a\u2028b\u2029c"

        @api_method("api.async")
        async def asynced(self, x):
            return x * 2

    b.register_api(Api())
    return b


class _Window:
    def __init__(self):
        self.scripts = []

    def evaluate_js(self, code):
        self.scripts.append(code)


# ---------------------------- Bridge RPC API ----------------------------------

@pytest.mark.parametrize("method,code", [
    ("", "METHOD_NOT_FOUND"),
    ("does.not.exist", "METHOD_NOT_FOUND"),
])
def test_unknown_method_stable_code(bridge, method, code):
    r = bridge.call(method)
    assert r["ok"] is False and r["error"]["code"] == code


def test_string_params_rejected(bridge):
    r = bridge.call("api.echo", "a string")
    assert r["error"]["code"] == "INVALID_PARAMS"


@pytest.mark.parametrize("method", ["api.nan", "api.inf"])
def test_non_json_result_stable_code(bridge, method):
    r = bridge.call(method)
    assert r["ok"] is False and r["error"]["code"] == "INVALID_RESULT"


def test_internal_error_does_not_leak_message(bridge):
    r = bridge.call("api.boom")
    assert r["error"]["code"] == "INTERNAL_ERROR"
    assert "internal detail" not in str(r)


def test_request_id_is_echoed(bridge):
    r = bridge.call("api.echo", {"x": 1}, request_id="rid-123")
    assert r["requestId"] == "rid-123"


def test_async_handler_resolved(bridge):
    assert bridge.call("api.async", {"x": 5})["data"] == 10


def test_emit_escapes_u2028_u2029(bridge):
    w = _Window()
    bridge.set_window(w)
    bridge.emit("evt", {"text": "a\u2028b\u2029c"})
    assert "\u2028" not in w.scripts[0] and "\u2029" not in w.scripts[0]
    assert "\\u2028" in w.scripts[0]


def test_u2028_result_survives_rpc(bridge):
    r = bridge.call("api.u2028")
    assert r["ok"] is True and r["data"] == "a\u2028b\u2029c"


# ---------------------------- REST /api API -----------------------------------

def test_api_method_status_codes(settings):
    c = TestClient(build_asgi_app(settings))
    assert c.get("/api/health").status_code == 200
    assert c.get("/api/openapi.json").status_code == 200
    assert c.get("/api/docs").status_code == 200
    assert c.get("/api/redoc").status_code == 200
    assert c.get("/api/nope").status_code == 404
    assert c.post("/api/health").status_code == 405


def test_openapi_contract(settings):
    c = TestClient(build_asgi_app(settings))
    spec = c.get("/api/openapi.json").json()
    assert spec["openapi"].startswith("3.")
    assert spec["info"]["title"] == "API Demo API"
    assert "/health" in spec["paths"]
    assert c.get("/api/health").json() == {"status": "ok", "app": "API Demo"}


# ---------------------------- FastHTML root API --------------------------------

def test_framework_endpoints_content_type(settings):
    c = TestClient(build_asgi_app(settings))
    for path in ("/__forge/health", "/__forge/version"):
        r = c.get(path)
        assert r.status_code == 200
        assert "application/json" in r.headers["content-type"]
    assert c.get("/__forge/version").json()["framework"] == "fasthtml_desktop"


# ---------------------------- FastMCP tools API --------------------------------

def test_mcp_tool_real_call(settings):
    def add(a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    srv = build_mcp_server(settings, {"math.add": add}, role="deployer")
    names = [t.name for t in asyncio.run(srv.list_tools())]
    assert "math_add" in names
    result = asyncio.run(srv.call_tool("math_add", {"a": 2, "b": 3}))
    assert result.is_error is False
    assert "5" in str(result.structured_content)


def test_mcp_auditor_filters_write_tools(settings):
    def dummy():
        return None

    srv = build_mcp_server(settings, {}, role="auditor")
    names = [t.name for t in asyncio.run(srv.list_tools())]
    assert "read_file" in names and "write_file" not in names


# ---------------------------- CLI API -----------------------------------------

def test_cli_no_command_exits_two():
    with pytest.raises(SystemExit) as exc:
        make_parser().parse_args([])
    assert exc.value.code == 2


def test_cli_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for cmd in ("new", "doctor", "build", "dev", "icon"):
        assert cmd in out


def test_cli_doctor_hander_exit_zero(capsys):
    assert main(["doctor", "--json"]) == 0
    assert '"python"' in capsys.readouterr().out
