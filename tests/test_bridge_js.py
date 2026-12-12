"""Prove-It: the browser bridge script was a 3-line stub with no requestId,
timeout, PpxError or event dispatch — PPX's ppx-js has all four. This pins the
served bridge resource to the ppx-js-equivalent capabilities.

0.2.134: the bridge is a self-origin resource (CSP-safe), not an inline script.
"""
from fasthtml.common import Div
from fastapi.testclient import TestClient
from fasthtml_desktop.ui import BRIDGE_SCRIPT_PATH, create_ui


def _bridge_js():
    app, rt = create_ui("x")

    @rt("/")
    def index():
        return Div("x")

    return TestClient(app).get(BRIDGE_SCRIPT_PATH).text


def test_bridge_has_request_id():
    js = _bridge_js()
    assert "requestId" in js or "randomUUID" in js


def test_bridge_has_timeout():
    js = _bridge_js()
    assert "TIMEOUT" in js and ("timeoutMs" in js or "DEFAULT_TIMEOUT" in js)


def test_bridge_has_error_class():
    js = _bridge_js()
    assert "PpxError" in js or "BridgeError" in js


def test_bridge_has_event_dispatch():
    js = _bridge_js()
    assert "__forgeDispatch" in js and "addEventListener" in js and "pywebviewready" in js


def test_bridge_exposes_call_ready_on():
    js = _bridge_js()
    assert "call" in js and "ready" in js and "on(" in js
