"""FastHTML UI layer contract — the missing tests, now that we know
python-fasthtml 0.15.2 IS installed (distribution name python-fasthtml,
import name fasthtml). Tests drive the REAL library, no mocks.

Covers ui.create_ui() and ui.find_free_port(), plus the FastHTML/pywebview
integration pattern (server-rendered routes + bridge bootstrap script).
"""

import socket


def test_fasthtml_is_really_installed():
    import importlib.metadata as md
    assert md.version("python-fasthtml")
    import fasthtml
    from fasthtml.common import fast_app, Div, Script
    assert callable(fast_app)


def test_create_ui_returns_app_and_router():
    from fasthtml_desktop.ui import create_ui
    app, rt = create_ui("Demo")
    assert app is not None
    assert callable(rt)


def test_create_ui_router_registers_and_serves_route():
    """A route defined via the returned router responds with rendered HTML."""
    from fasthtml.common import Div, H1
    from fasthtml_desktop.ui import create_ui

    app, rt = create_ui("Demo")

    @rt("/")
    def index():
        return Div(H1("Hello FastHTML-Desktop"))

    from fastapi.testclient import TestClient
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Hello FastHTML-Desktop" in resp.text


def test_create_ui_injects_bridge_script():
    """The generated page must include the pywebview bridge bootstrap."""
    from fasthtml.common import Div, P
    from fastapi.testclient import TestClient
    from fasthtml_desktop.ui import BRIDGE_SCRIPT_PATH, create_ui

    app, rt = create_ui("Demo")

    @rt("/")
    def index():
        return Div(P("x"))

    client = TestClient(app)
    html = client.get("/").text
    assert f'src="{BRIDGE_SCRIPT_PATH}"' in html
    resp = client.get(BRIDGE_SCRIPT_PATH)
    assert resp.status_code == 200, resp.text
    assert "pywebview.api.call" in resp.text


def test_create_ui_loads_bridge_as_external_self_origin_script():
    """0.2.134: the bridge script must be a SELF-origin external script.

    Browser verification caught the framework's own CSP (`script-src 'self'`)
    blocking FastHTML's inline bridge `<script>`, so `window.forge` never
    existed. Serving the same constant from `/__forge/bridge.js` keeps the
    CSP closed to remote CDNs AND to inline script injection.
    """
    from fasthtml.common import Div
    from fastapi.testclient import TestClient
    from fasthtml_desktop.ui import BRIDGE_SCRIPT_PATH, create_ui

    app, rt = create_ui("Demo")

    @rt("/")
    def index():
        return Div("x")

    client = TestClient(app)
    html = client.get("/").text
    assert f'src="{BRIDGE_SCRIPT_PATH}"' in html, html
    assert "window.forge = Object.freeze" not in html, \
        "the bridge must not be inlined under a self-only CSP"

    resp = client.get(BRIDGE_SCRIPT_PATH)
    assert resp.status_code == 200, resp.text
    assert "javascript" in resp.headers.get("content-type", ""), resp.headers
    body = resp.text
    assert "__forgeDispatch" in body
    assert "window.forge = Object.freeze" in body
    assert "sdui_render" in body


def test_bridge_script_ships_the_sdui_consumer():
    """0.2.123 (R2 JS face): forge.sdui subscribes BEFORE the initial fetch,
    drops a fetch result an update has already superseded, and is frozen into
    window.forge alongside call/on/ready.

    0.2.141: forge.ready() also completes on the Python-side bridge.ready
    signal, and a bridge.ready that arrives before the page attaches is
    remembered so a later ready() resolves immediately.
    """
    from fasthtml.common import Div, P
    from fastapi.testclient import TestClient
    from fasthtml_desktop.ui import BRIDGE_SCRIPT_PATH, create_ui

    app, rt = create_ui("Demo")

    @rt("/")
    def index():
        return Div(P("x"))

    client = TestClient(app)
    html = client.get("/").text
    assert f'src="{BRIDGE_SCRIPT_PATH}"' in html, html
    bridge = client.get(BRIDGE_SCRIPT_PATH).text
    assert "async function sdui(name, render, fetch, mount)" in bridge
    assert "'sdui.' + name" in bridge
    assert "let seen = false" in bridge                     # supersede guard
    assert "if (!seen) render(initial)" in bridge           # stale fetch dropped
    assert "if (render == null && mount) render = (tree)=>{ sdui_render(tree, mount); };" in bridge  # 0.2.127 default renderer
    assert "function sdui_render(tree, mount)" in bridge    # 0.2.125 reference renderer
    assert "Object.freeze({call, on, ready, sdui, sdui_render, PpxError})" in bridge
    assert "t.__forgeBridgeReady" in bridge, bridge
    assert "'bridge.ready'" in bridge, bridge
    assert "offBridge = on('bridge.ready'" in bridge, bridge


def test_find_free_port_returns_usable_port():
    from fasthtml_desktop.ui import find_free_port
    port = find_free_port()
    assert isinstance(port, int) and 5001 <= port < 6000
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", port))  # free for real
