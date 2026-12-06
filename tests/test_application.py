"""Application assembly contract — PPX lifecycle + FastHTML-Desktop ASGI serving."""

import pytest

from fasthtml_desktop.application import Application
from fasthtml_desktop.settings import Settings


@pytest.fixture
def app(tmp_path, monkeypatch):
    # Build a real Settings from a minimal forge.toml (real code, no mock).
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    toml = tmp_path / "forge.toml"
    toml.write_text(
        '[project]\nname = "Demo"\nslug = "demo"\nversion = "1.0.0"\n'
        'identifier = "com.example.demo"\ndeveloper = "Dev"\nformat = 6\n'
        'windowsAppId = "F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi = "1.0"\njavascriptApi = "1.0"\ndataSchema = "1"\n',
        encoding="utf-8",
    )
    return Application(Settings.load(toml))


def test_core_apis_registered(app):
    names = app.bridge._methods
    for name in ("system.getAppInfo", "system.getOwner", "window.minimize",
                 "storage.get", "storage.set", "storage.delete"):
        assert name in names


def test_build_asgi_returns_fastapi_with_health_and_version(app):
    from fastapi.testclient import TestClient
    asgi = app.build_asgi()
    # Health/version now live in a mounted /__forge sub-app; assert through real
    # HTTP requests rather than brittle route introspection (per fasthtml-desktop
    # skill: don't write fragile structural tests).
    client = TestClient(asgi)
    assert client.get("/__forge/health").status_code == 200
    assert client.get("/__forge/version").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200


def test_custom_asgi_app_is_reused(app):
    sentinel = object()
    app.asgi_app = sentinel
    assert app.build_asgi() is sentinel


def test_system_info_returns_app_metadata(app):
    out = app.bridge.call("system.getAppInfo")
    assert out["ok"] is True
    assert out["data"]["name"] == "Demo"
    assert out["data"]["version"] == "1.0.0"


def test_register_api_exposes_decorated_method(app):
    from fasthtml_desktop import api_method
    class Api:
        @api_method("biz.ping")
        def ping(self):
            return "pong"
    app.register_api(Api())
    assert app.bridge.call("biz.ping")["data"] == "pong"


def test_storage_api_roundtrip(app):
    app.bridge.call("storage.set", {"key": "k", "value": 7})
    assert app.bridge.call("storage.get", {"key": "k"})["data"] == 7
