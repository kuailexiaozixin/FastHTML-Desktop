"""Regression guards — pin every fix made across the audit/API/UI/functional rounds.

This is NOT a re-test of features; it guards against RE-BREAKING specific bugs
that were found and fixed earlier:
  - register_api class-object support + actionable error (API round)
  - Bridge.methods read-only view (architecture round)
  - applicationUpdate RPC wiring (PPX round)
  - mcp_tools built-ins registered into MCP server (audit round 1)
  - build -> create_installer wiring + CLI icon command (audit round 2)
  - server layer extraction + FastHTML/FastAPI coexistence
  - scaffold template module-level @api_method (integration round)
  - truthful install docs + namespaced README example
  - lazy public API resolution
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import types
from collections.abc import Mapping
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fasthtml_desktop.application import Application
from fasthtml_desktop.bridge import Bridge, api_method
from fasthtml_desktop.cli import make_parser
from fasthtml_desktop.commands.new import run as new_project
from fasthtml_desktop.mcp.server import build_mcp_server
from fasthtml_desktop.server import build_asgi_app
from fasthtml_desktop.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Reg"\nslug="reg"\nversion="1.0.0"\n'
        'identifier="com.x.reg"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _Api:
    @api_method("api.greet")
    def greet(self):
        return "hi"


# --- API round fixes -----------------------------------------------------------

def test_regression_register_api_class_object_callable():
    b = Bridge()
    b.register_api(_Api)
    assert b.call("api.greet")["data"] == "hi"


def test_regression_module_class_error_is_actionable():
    module = types.ModuleType("m")
    module.Api = _Api
    with pytest.raises(ValueError) as exc:
        Bridge().register_api(module)
    assert "api.greet" in str(exc.value)


def test_regression_bridge_methods_is_read_only():
    assert isinstance(Bridge().methods, Mapping)
    with pytest.raises(TypeError):
        Bridge().methods["x"] = lambda: None  # type: ignore[index]


# --- PPX round: updater RPC wiring ---------------------------------------------

def test_regression_updater_rpcs_registered(settings):
    app = Application(settings)
    for name in ("applicationUpdate.check", "applicationUpdate.download", "applicationUpdate.cancel"):
        assert name in app.bridge.methods


# --- audit round 1: mcp_tools wired --------------------------------------------

def test_regression_mcp_builtin_tools_registered(settings):
    server = build_mcp_server(settings, {}, role="deployer")
    names = [t.name for t in asyncio.run(server.list_tools())]
    assert "read_file" in names and "git_status" in names and "ask_user" in names


# --- audit round 2: build/CLI wiring -------------------------------------------

def test_regression_build_wires_installer():
    src = (ROOT / "src/fasthtml_desktop/commands/build.py").read_text(encoding="utf-8")
    assert "create_installer" in src


def test_regression_cli_has_icon_command():
    assert "icon" in make_parser().format_help()


# --- architecture round --------------------------------------------------------

def test_regression_server_layer_asgi_and_coexistence(settings):
    app = build_asgi_app(settings)
    assert type(app).__module__.startswith("fasthtml")  # FastHTML is the UI core
    client = TestClient(app)
    assert client.get("/__forge/health").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200


def test_regression_application_delegates_to_server(settings):
    app = Application(settings)
    asgi = app.build_asgi()
    assert type(asgi).__module__.startswith("fasthtml")
    assert TestClient(asgi).get("/__forge/health").status_code == 200


# --- integration round: scaffold -----------------------------------------------

def test_regression_scaffold_module_level_api_method(tmp_path):
    project = new_project("Reg App", str(tmp_path))
    code = (project / "api" / "api.py").read_text(encoding="utf-8")
    assert "class Api" not in code
    assert '@api_method("user.greet")' in code


# --- docs truthfulness ---------------------------------------------------------

def test_regression_no_false_pip_install_in_readme():
    txt = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "pip install fasthtml_desktop" not in txt
    assert "NOT published to PyPI" in txt


def test_regression_readme_namespaced_example():
    txt = (ROOT / "README.md").read_text(encoding="utf-8")
    assert '@api_method("user.greet")' in txt
    assert "window.pywebview.api.call" not in txt


# --- lazy public API -----------------------------------------------------------

def test_regression_lazy_public_api_all_resolve():
    import fasthtml_desktop as fhd
    for name in fhd.__all__:
        assert hasattr(fhd, name), name
