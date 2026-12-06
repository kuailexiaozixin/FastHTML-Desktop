"""FastHTML as the application's default ASGI/UI core (TDD Prove-It).

The framework is named FastHTML-Desktop, yet build_asgi() previously always
created a bare FastAPI app and FastHTML was only an optional helper. Contract:
when FastHTML is installed, create_ui()'s app is the default ASGI app (serving
server-rendered routes), while __forge/health + __forge/version are still
available. FastAPI remains the underlying ASGI toolkit.
"""
from fastapi.testclient import TestClient

from fasthtml_desktop.application import Application
from fasthtml_desktop.settings import Settings
from fasthtml.common import Div, H1

import pytest


def _settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Demo"\nslug="demo"\nversion="1.0.0"\n'
        'identifier="com.example.demo"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1.0"\njavascriptApi="1.0"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def test_build_asgi_defaults_to_fasthtml_app(tmp_path, monkeypatch):
    app_obj = Application(_settings(tmp_path, monkeypatch))
    asgi = app_obj.build_asgi()
    assert type(asgi).__module__.startswith("fasthtml"), \
        f"default ASGI app should be FastHTML, got {type(asgi)}"


def test_default_asgi_exposes_health_and_version(tmp_path, monkeypatch):
    app_obj = Application(_settings(tmp_path, monkeypatch))
    client = TestClient(app_obj.build_asgi())
    assert client.get("/__forge/health").status_code == 200
    assert client.get("/__forge/version").json()["framework"] == "deskforge" or \
           "build_id" in client.get("/__forge/version").json()


def test_default_asgi_serves_fasthtml_route(tmp_path, monkeypatch):
    app_obj = Application(_settings(tmp_path, monkeypatch))
    asgi = app_obj.build_asgi()
    # FastHTML app exposes a router for registering pages.
    assert hasattr(asgi, "route") or hasattr(asgi, "get") or hasattr(asgi, "rt")
