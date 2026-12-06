"""End-to-end test — the complete user journey, real side effects.

Journey A (runtime): forge new (scaffold) -> Settings.load -> create_application
  -> RPC roundtrip -> FastHTML UI render -> FastMCP tools.
Journey B (packaging): forge new -> icon generation -> PyInstaller spec generation
  (with fasthtml collect_submodules, without requiring gui/dist for SSR) -> installer path.

Uses real PIL / real files / real imports; no core mocks. The `pip install -e .`
source-install step is verified separately in the regression report (install docs
are pinned by test_install_docs.py); here we exercise the in-process API surface.
"""
from __future__ import annotations

import asyncio
import importlib.util
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from fasthtml_desktop.commands.new import run as new_project
from fasthtml_desktop.settings import Settings


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    return new_project("Journey App", str(tmp_path))


def test_e2e_runtime_journey(project):
    from fasthtml_desktop import create_application, create_ui
    from fasthtml.common import Div, H1

    settings = Settings.load(project / "forge.toml")
    # Real flow: app.py builds a FastHTML UI with routes, passes it as asgi_app.
    ui_app, rt = create_ui("Journey App")

    @rt("/")
    def index():
        return Div(H1("Journey App"))

    app = create_application(settings, asgi_app=ui_app)
    # business RPC from generated api/api.py
    r = app.bridge.call("user.greet", {"name": "E2E"})
    assert r["ok"] and "Journey App" in r["data"]["message"]
    # FastHTML UI through the app's ASGI
    client = TestClient(app.build_asgi())
    page = client.get("/")
    assert page.status_code == 200 and "Journey App" in page.text
    assert client.get("/__forge/health").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200
    # MCP tools from the same app
    from fasthtml_desktop.mcp.server import build_mcp_server
    srv = build_mcp_server(settings, app.bridge.methods, role="deployer")
    names = [t.name for t in asyncio.run(srv.list_tools())]
    assert "user_greet" in names and "read_file" in names


def test_e2e_packaging_journey(project, tmp_path):
    from fasthtml_desktop.commands.icon import generate_icons
    from fasthtml_desktop.pkg.installer import installer_path
    from fasthtml_desktop.pkg.spec import create_spec

    settings = Settings.load(project / "forge.toml")
    # 1. icon set from one source image
    src = tmp_path / "src.png"
    Image.new("RGBA", (512, 512), (1, 2, 3, 255)).save(src)
    made = generate_icons(src, settings.asset_dir)
    assert {p.name for p in made} == {"logo.png", "logo.ico", "logo.icns"}
    # 2. spec (SSR: no gui/dist; fasthtml submodules collected)
    assert not settings.frontend_dir.exists()
    spec = create_spec(project, settings, console=False)
    text = spec.read_text(encoding="utf-8")
    assert "collect_submodules('fasthtml')" in text
    assert "from PyInstaller.utils.hooks import collect_submodules" in text
    # 3. installer naming per platform
    name = installer_path(project, settings).name
    assert "Journey App" in name and ("Windows" in name or "macOS" in name or "Linux" in name)
