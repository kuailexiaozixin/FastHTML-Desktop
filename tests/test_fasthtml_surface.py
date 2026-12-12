"""0.2.133 — FastHTML as the framework's first-class surface (user correction, deepening).

The audit behind this round: the runtime already served FastHTML by default
(test_fasthtml_core pins it), but the surface was implicit — pages were
registered by reaching into create_ui() by hand, the served app and the
router were easy to confuse, and a fresh app's "/" served a bare probe
surface with no FastHTML identity. These tests pin the first-class surface:

  * ``app.build_asgi()`` serves the framework identity page at "/" when the
    app registered no page of its own (FastHTML-rendered, bridge injected);
  * ``app.ui(name, path)`` registers pages on the SERVED app's router, with
    duplicate paths refused by name;
  * a user page (via ``ui()`` or a template ``@rt("/")``) always wins "/" —
    the default never shadows user content;
  * a caller-supplied non-FastHTML ASGI app keeps the identity contract and
    reports ``ui_router`` honestly unavailable.

Each test is a mutation check: revert the 0.2.133 surface and this file
goes red.
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fasthtml.common import Div, H1

from fasthtml_desktop.application import Application
from fasthtml_desktop.settings import Settings
from fasthtml_desktop.ui import BRIDGE_SCRIPT_PATH, create_ui


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Surf"\nslug="surf"\nversion="1.0.0"\n'
        'identifier="com.x.surf"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


# --- the default identity page -------------------------------------------------------------------

def test_default_root_serves_the_fasthtml_identity_page(settings):
    app = Application(settings)
    client = TestClient(app.build_asgi())
    root = client.get("/")
    assert root.status_code == 200, root.text
    assert "Surf" in root.text, root.text                       # project name rendered
    assert "Powered by FastHTML-Desktop" in root.text, root.text
    assert f'src="{BRIDGE_SCRIPT_PATH}"' in root.text           # 0.2.134: self-origin bridge, CSP-safe
    bridge = client.get(BRIDGE_SCRIPT_PATH).text
    assert "__forgeDispatch" in bridge
    assert app.ui_pages == [{"name": "framework-home", "path": "/"}], app.ui_pages


def test_default_page_is_served_exactly_once(settings):
    """Repeated build_asgi() calls never stack a second identity page."""
    app = Application(settings)
    app.build_asgi()
    app.build_asgi()
    assert app.ui_pages == [{"name": "framework-home", "path": "/"}], app.ui_pages


def test_health_and_version_survive_the_default_surface(settings):
    app = Application(settings)
    client = TestClient(app.build_asgi())
    assert client.get("/__forge/health").status_code == 200
    assert client.get("/__forge/version").status_code == 200


# --- app.ui(): the public page surface ------------------------------------------------------------

def test_ui_registers_a_page_on_the_served_app(settings):
    app = Application(settings)

    @app.ui("about", "/about")
    def about():
        return Div(H1("ABOUT PAGE"))

    client = TestClient(app.build_asgi())
    resp = client.get("/about")
    assert resp.status_code == 200 and "ABOUT PAGE" in resp.text, resp.text
    assert {"name": "about", "path": "/about"} in app.ui_pages, app.ui_pages


def test_user_root_page_wins_over_the_default(settings):
    """Registered before the first serve: the user's "/" is never shadowed."""
    app = Application(settings)

    @app.ui("home")
    def home():
        return Div(H1("MY OWN HOME"))

    client = TestClient(app.build_asgi())
    root = client.get("/")
    assert "MY OWN HOME" in root.text, root.text
    assert "Powered by FastHTML-Desktop" not in root.text, root.text
    assert app.ui_pages == [{"name": "home", "path": "/"}], app.ui_pages


def test_duplicate_page_path_is_refused_by_name(settings):
    app = Application(settings)

    @app.ui("one", "/dup")
    def one():
        return Div("1")

    with pytest.raises(ValueError, match="已注册"):
        @app.ui("two", "/dup")
        def two():
            return Div("2")


@pytest.mark.parametrize("bad", ["", "relative", None])
def test_bad_page_paths_are_refused(settings, bad):
    app = Application(settings)
    with pytest.raises(ValueError, match="页面路径"):
        app.ui("bad", bad)  # type: ignore[arg-type]


def test_ui_pages_returns_a_defensive_copy(settings):
    app = Application(settings)
    app.build_asgi()
    snapshot = app.ui_pages
    snapshot.append({"name": "forged", "path": "/forged"})
    assert app.ui_pages == [{"name": "framework-home", "path": "/"}], app.ui_pages


# --- caller-supplied apps: identity preserved, surface honest -------------------------------------

def test_template_supplied_app_keeps_its_own_root(settings):
    """The scaffold shape: run_project(asgi_app=create_ui app with @rt("/")).
    The framework default page must NOT shadow the template's own root."""
    tpl_app, rt = create_ui("TemplateApp")

    @rt("/")
    def index():
        return Div(H1("TEMPLATE HOME"))

    app = Application(settings, asgi_app=tpl_app)
    client = TestClient(app.build_asgi())
    root = client.get("/")
    assert "TEMPLATE HOME" in root.text, root.text
    assert "Powered by FastHTML-Desktop" not in root.text, root.text


def test_non_fasthtml_supplied_app_reports_no_ui_router(settings):
    """Identity contract holds (same object back); ui surface says so honestly."""
    mine = FastAPI()
    app = Application(settings, asgi_app=mine)
    assert app.build_asgi() is mine
    with pytest.raises(ValueError, match="FastHTML"):
        _ = app.ui_router
    with pytest.raises(ValueError, match="FastHTML"):
        app.ui("x", "/x")
    # ...and the probe surface still mounted onto the caller's app.
    assert TestClient(mine).get("/__forge/health").status_code == 200


def test_ui_router_is_the_served_apps_router(settings):
    """Registering through ui_router lands on the app build_asgi() serves."""
    app = Application(settings)

    @app.ui_router("/via-router")
    def page():
        return Div(H1("VIA ROUTER"))

    client = TestClient(app.build_asgi())
    assert "VIA ROUTER" in client.get("/via-router").text
