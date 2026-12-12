"""Architecture refactor contract (RED first).

Goal: Application was a god object (10 deps) mixing HTTP-serving with lifecycle.
Extract a dedicated server layer: fasthtml_desktop.server owns ASGI construction
(FastHTML UI + mounted FastAPI /api) and uvicorn lifecycle. Application delegates,
keeping every public API unchanged. Also remove the cross-module private access
to bridge._methods by adding a public read-only Bridge.methods view.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]


def _settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname = "Demo"\nslug = "demo"\nversion = "1.0.0"\n'
        'identifier = "com.example.demo"\ndeveloper = "Dev"\nformat = 6\n'
        'windowsAppId = "F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi = "1.0"\njavascriptApi = "1.0"\ndataSchema = "1"\n',
        encoding="utf-8",
    )
    from fasthtml_desktop.settings import Settings
    return Settings.load(p)


# --- 1. server layer exists and owns ASGI construction -------------------------

def test_server_module_exists():
    from fasthtml_desktop import server  # noqa: F401
    assert callable(server.build_asgi_app)


def test_build_asgi_app_is_fasthtml_with_mounted_api(tmp_path, monkeypatch):
    from fasthtml_desktop.server import build_asgi_app
    settings = _settings(tmp_path, monkeypatch)
    app = build_asgi_app(settings)
    assert type(app).__module__.startswith("fasthtml")
    client = TestClient(app)
    assert client.get("/__forge/health").status_code == 200
    assert client.get("/__forge/version").json()["framework"] == "fasthtml_desktop"
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200


def test_build_asgi_app_respects_supplied_app(tmp_path, monkeypatch):
    from fasthtml_desktop.server import build_asgi_app
    sentinel = object()
    assert build_asgi_app(_settings(tmp_path, monkeypatch), asgi_app=sentinel) is sentinel


# --- 2. Application delegates, public API unchanged -----------------------------

def test_application_build_asgi_matches_server_layer(tmp_path, monkeypatch):
    from fasthtml_desktop.application import Application
    from fasthtml_desktop.server import build_asgi_app
    settings = _settings(tmp_path, monkeypatch)
    a = Application(settings)
    app = a.build_asgi()
    assert type(app).__module__.startswith("fasthtml")
    assert TestClient(app).get("/__forge/health").status_code == 200
    assert a.asgi_app is app
    # Both paths yield equivalent route sets — with ONE intentional delta
    # (0.2.133): Application.build_asgi installs the framework's FastHTML
    # identity page at "/", which the bare server layer does not.
    app_paths = {getattr(r, "path", "") for r in app.routes}
    srv_paths = {getattr(r, "path", "") for r in build_asgi_app(settings).routes}
    assert app_paths == srv_paths | {"/"}, (app_paths, srv_paths)
    assert "Powered by FastHTML-Desktop" in TestClient(app).get("/").text


def test_application_source_no_longer_builds_asgi_inline():
    src = (ROOT / "src/fasthtml_desktop/application.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    # No inline `from fastapi import FastAPI` inside application.py any more.
    has_fastapi_import = any(
        isinstance(n, ast.ImportFrom) and n.module == "fastapi" for n in ast.walk(tree)
    )
    assert not has_fastapi_import, "application.py must delegate ASGI build to server.py"
    # It must call the server layer.
    assert "build_asgi_app" in src


# --- 3. Bridge public read-only methods view; no cross-module private access ----

def test_bridge_exposes_public_methods_view(tmp_path, monkeypatch):
    from fasthtml_desktop.bridge import Bridge, api_method
    b = Bridge()

    class Api:
        @api_method("biz.ping")
        def ping(self):
            return "pong"

    b.register_api(Api())
    assert "biz.ping" in b.methods
    # read-only view
    with pytest.raises(TypeError):
        b.methods["x"] = lambda: None


def test_no_cross_module_private_bridge_access():
    for p in (ROOT / "src/fasthtml_desktop").rglob("*.py"):
        if p.name == "bridge" or p.parent.name == "bridge":
            continue  # bridge itself may use its own private state
        txt = p.read_text(encoding="utf-8")
        assert ".bridge._methods" not in txt and "bridge._methods" not in txt, (
            f"{p} still reaches into bridge._methods"
        )
