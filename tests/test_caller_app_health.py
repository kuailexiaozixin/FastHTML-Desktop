"""Prove-It: when a caller supplies its own FastHTML app (the REAL `forge dev`
flow: app.py calls run_project(asgi_app=app)), the framework dropped the
/__forge/health and /__forge/version endpoints — yet startup readiness probes
/__forge/health and runtime_bridge polls /__forge/version. Result: a scaffolded
app could never start (readiness timeout) — invisible to unit tests that only
checked `build_asgi() is sentinel`.

Fix must preserve the identity contract (return the SAME object) and be idempotent.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fasthtml_desktop.server import build_asgi_app, HEALTH_PATH, VERSION_PATH
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "f.toml"
    p.write_text(
        '[project]\nname="Caller"\nslug="caller"\nversion="2.0.0"\n'
        'identifier="com.x.caller"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def _caller_fasthtml_app():
    from fasthtml_desktop.ui import create_ui
    from fasthtml.common import Div, H1
    app, rt = create_ui("Caller App")
    @rt("/")
    def index():
        return Div(H1("Caller App"))
    return app


def test_caller_app_gets_framework_health_and_version(settings):
    caller = _caller_fasthtml_app()
    out = build_asgi_app(settings, asgi_app=caller)
    assert out is caller  # identity contract preserved
    client = TestClient(out)
    assert client.get("/").status_code == 200  # user's UI intact
    assert client.get(HEALTH_PATH).status_code == 200
    # README/API-GUIDE promise FastAPI /api OpenAPI even in the real `forge dev`
    # flow where the caller supplies its own app. A caller app must get it too.
    assert client.get("/api/openapi.json").status_code == 200
    assert client.get("/api/health").status_code == 200
    v = client.get(VERSION_PATH)
    assert v.status_code == 200 and v.json()["build_id"] == "2.0.0"


def test_caller_app_mount_is_idempotent(settings):
    caller = _caller_fasthtml_app()
    build_asgi_app(settings, asgi_app=caller)
    build_asgi_app(settings, asgi_app=caller)
    client = TestClient(caller)
    assert client.get(HEALTH_PATH).status_code == 200
    assert client.get(HEALTH_PATH).json()["status"] == "ok"
