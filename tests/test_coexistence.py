"""FastHTML + FastAPI COEXISTENCE contract.

FastHTML and FastAPI are compatible (both Starlette-based); this framework
serves server-rendered UI from FastHTML AND a mounted FastAPI sub-app for JSON
APIs / OpenAPI / docs. Neither replaces the other. Previously build_asgi()
picked one OR the other; this pins coexistence.
"""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from fasthtml_desktop.settings import Settings
from fasthtml_desktop.application import Application
from fasthtml_desktop.ui import create_ui


def _app(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Demo"\nslug="demo"\nversion="1.0.0"\n'
        'identifier="com.example.demo"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1.0"\njavascriptApi="1.0"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Application(Settings.load(p))


def test_build_asgi_has_fasthtml_ui_and_mounted_api(tmp_path, monkeypatch):
    a = _app(tmp_path, monkeypatch)
    asgi = a.build_asgi()
    assert type(asgi).__module__.startswith("fasthtml")
    # FastAPI sub-app is mounted at /api
    mounted = [getattr(r, "path", "") for r in asgi.routes]
    assert any(str(p).startswith("/api") for p in mounted), mounted


def test_ui_and_api_routes_both_respond(tmp_path, monkeypatch):
    from fasthtml.common import Div, H1
    a = _app(tmp_path, monkeypatch)
    asgi = a.build_asgi()

    @asgi.route("/hello")
    def hello():
        return Div(H1("Hello from FastHTML"))

    client = TestClient(asgi)
    assert "Hello from FastHTML" in client.get("/hello").text
    assert client.get("/__forge/health").status_code == 200
    assert client.get("/api/openapi.json").status_code == 200
    assert client.get("/api/docs").status_code == 200


def test_mounted_fastapi_supplies_response_model_and_di(tmp_path, monkeypatch):
    """The FastAPI sub-app keeps its distinctive behavior (DI + response_model)."""
    from pydantic import BaseModel

    class Item(BaseModel):
        id: int
        name: str

    api = FastAPI()

    @api.get("/items/{item_id}", response_model=Item)
    def get_item(item_id: int, q: str = ""):
        return Item(id=item_id, name=f"item-{q}")

    ui, rt = create_ui("Demo")
    ui.mount("/api", api)

    client = TestClient(ui)
    resp = client.get("/api/items/7?q=x")
    assert resp.status_code == 200
    assert resp.json() == {"id": 7, "name": "item-x"}


def test_explicit_asgi_app_still_wins(tmp_path, monkeypatch):
    sentinel = FastAPI(title="explicit")
    a = _app(tmp_path, monkeypatch)
    a.asgi_app = sentinel
    assert a.build_asgi() is sentinel
