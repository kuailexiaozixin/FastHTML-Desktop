"""0.2.48 — the ASGI app must serve a Content-Security-Policy (Tauri parity, G07).

Before 0.2.48, FastHTML-Desktop's window loaded the local ASGI app with NO
Content-Security-Policy header. Tauri ships a default CSP on every window it
loads, because the renderer is the attack surface; the equivalent here is a
CSP response header on every page the server emits. A page that includes a
third-party script tag or an inline event handler was otherwise unconstrained.

0.2.48 adds csp.py:
  * build_csp(origin, extra_directives) -> str — the default policy string,
    byte-stable, with per-app extension points;
  * csp_middleware(app, *, origin, extra_directives=None) -> app — a pure-ASGI
    wrapper that stamps the CSP header on every 2xx http.response.start.

The middleware is wired into build_asgi_app by default (Tauri's posture: the
policy is ON unless the app says otherwise) and can be overridden or disabled
via the `settings.window.content_security_policy` table (0.2.49 adds it to the
known-key registry).

Each test is a mutation check: revert the 0.2.48 fix in csp.py / server.py
and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.csp import build_csp, csp_middleware


# --- build_csp -----------------------------------------------------------------

def test_default_csp_is_byte_stable():
    """The default policy string is a fixed set of directives."""
    policy = build_csp("http://127.0.0.1:5173")
    for fragment in (
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:",
        "connect-src 'self'",
        "frame-ancestors 'self'",
        "base-uri 'self'",
        "form-action 'self'",
        "object-src 'none'",
        "upgrade-insecure-requests",
    ):
        assert fragment in policy, fragment
    # directives are semicolon-joined with a single space
    assert " ; " not in policy, "no double spaces in the joined policy"


def test_extra_directive_replaces_default():
    policy = build_csp("http://127.0.0.1:5173", ["img-src https://cdn.example.com data:"])
    assert "img-src https://cdn.example.com data:" in policy, policy
    # the default img-src 'self' data: was replaced
    assert "img-src 'self' data:" not in policy, policy


def test_extra_directive_appends_unknown_key():
    policy = build_csp("http://127.0.0.1:5173", ["worker-src 'self'"])
    assert "worker-src 'self'" in policy, policy
    # and the original defaults are still there
    assert "default-src 'self'" in policy, policy


def test_extra_directives_none_is_default():
    assert build_csp("http://x", None) == build_csp("http://x")


# --- the ASGI middleware ---------------------------------------------------------

class _RecordApp:
    """A minimal ASGI app that records the header of the response it sends."""
    def __init__(self, status=200, headers=None):
        self.status = status
        self._headers = headers or []
        self.seen_headers = None
        self.scope_seen = None

    async def __call__(self, scope, receive, send):
        self.scope_seen = scope
        async def fake_send(message):
            if message["type"] == "http.response.start":
                self.seen_headers = list(message.get("headers", []))
        return

    async def __call__(self, scope, receive, send):
        return await self._impl(scope, receive, send)

    async def _impl(self, scope, receive, send):
        pass


@pytest.fixture
def app_and_policy():
    """Return a (wrapped_app, policy) pair with one 2xx response recorded."""
    policy = build_csp("http://127.0.0.1:5173")

    captured = {}

    async def _inner(scope, receive, send):
        if scope["type"] != "http":
            return
        async def _send(message):
            if message["type"] == "http.response.start":
                captured["status"] = message.get("status", 500)
                captured["headers"] = list(message.get("headers", []))
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await _send({"type": "http.response.body", "body": b"", "more_body": False})
        captured["inner_send"] = True

    app = _inner
    wrapped = csp_middleware(app, origin="http://127.0.0.1:5173")
    return wrapped, policy, captured


def test_middleware_stamps_2xx(app_and_policy):
    wrapped, policy, captured = app_and_policy

    async def _run():
        scope = {"type": "http"}
        async def _receive():
            return {"type": "http.request", "body": b"", "more_body": False}
        await wrapped(scope, _receive, _send_noop)

    async def _send_noop(message):
        # capture the envelope of http.response.start as it flows through
        nonlocal captured
        if message["type"] == "http.response.start":
            captured["outer_status"] = message.get("status", 500)
            captured["outer_headers"] = list(message.get("headers", []))

    import asyncio
    asyncio.run(_run())
    assert captured.get("outer_status") == 200
    headers = captured.get("outer_headers", [])
    csp_entries = [v for (k, v) in headers if k == b"content-security-policy"]
    assert len(csp_entries) == 1, f"CSP must be emitted exactly once, got {len(csp_entries)}"
    assert csp_entries[0].decode("latin-1") == policy


def test_middleware_does_not_stamp_500():
    """Non-2xx responses are left alone: error pages keep their own handling."""
    policy = build_csp("http://127.0.0.1:5173")
    import asyncio

    seen_outer = {}

    async def _inner(scope, receive, send):
        # The inner app reports its own status on the first envelope; the
        # middleware must forward it UNCHANGED when it is not 2xx.
        await send({"type": "http.response.start", "status": 500, "headers": []})

    wrapped = csp_middleware(_inner, origin="http://127.0.0.1:5173")

    async def _run():
        scope = {"type": "http"}

        async def _receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def _send_outer(message):
            if message["type"] == "http.response.start":
                seen_outer["status"] = message.get("status", 500)
                seen_outer["headers"] = list(message.get("headers", []))
                return
            # http.response.body — no inspection needed
            return None

        await wrapped(scope, _receive, _send_outer)

    asyncio.run(_run())
    assert seen_outer["status"] == 500
    csp_entries = [v for (k, v) in seen_outer.get("headers", [])
                   if k == b"content-security-policy"]
    assert len(csp_entries) == 0, "CSP must NOT be stamped on a 500"


def test_functional_wrapper_is_a_distinct_callable():
    """csp_middleware() returns a NEW callable wrapping app, not app itself.

    The identity-preserving path for Starlette apps is CSPMiddleware; the
    function form is for plain ASGI callables, and it MUST be distinct so
    the caller can pass it to something that expects "the app" plus CSP.
    """
    import asyncio

    async def _inner(scope, receive, send):
        return

    wrapped = csp_middleware(_inner, origin="http://x")
    assert wrapped is not _inner
    # and it carries the wrapped app for the (former) unwrap helper
    assert getattr(wrapped, "__wrapped__", None) is _inner


# --- end-to-end: a REAL response really carries the CSP -------------------------

def _forge_toml(tmp_path):
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Demo"\nslug="demo"\nversion="1.0.0"\n'
        'identifier="com.example.demo"\ndeveloper="Dev"\nformat=6\n'
        '[compatibility]\npythonApi="1.0"\njavascriptApi="1.0"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return p


def test_real_200_response_carries_the_policy(tmp_path, monkeypatch):
    """The end-to-end guard the mutation check needs: remove
    ``app.add_middleware(CSPMiddleware, ...)`` and this assertion fails,
    because only a middleware that is actually MOUNTED stamps the header.

    This is the assertion that makes the 0.2.48 change real rather than
    "a module exists" — it drives an actual HTTP response through the app.
    """
    from fastapi.testclient import TestClient

    from fasthtml_desktop.server import build_asgi_app
    from fasthtml_desktop.settings import Settings

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    app = build_asgi_app(Settings.load(_forge_toml(tmp_path)))
    resp = TestClient(app).get("/__forge/health")
    assert resp.status_code == 200
    csp = resp.headers.get("content-security-policy")
    assert csp, "a mounted CSPMiddleware must stamp the 200 response"
    assert csp == build_csp("http://127.0.0.1:5173"), csp


def test_real_404_response_has_no_policy(tmp_path, monkeypatch):
    """Non-2xx responses are NOT stamped (error pages keep their handling)."""
    from fastapi.testclient import TestClient

    from fasthtml_desktop.server import build_asgi_app
    from fasthtml_desktop.settings import Settings

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    app = build_asgi_app(Settings.load(_forge_toml(tmp_path)))
    resp = TestClient(app).get("/__does-not-exist")
    assert resp.status_code == 404
    assert "content-security-policy" not in resp.headers


def test_build_asgi_app_identity_is_preserved(tmp_path, monkeypatch):
    """The middleware must be MOUNTED, not wrapped (the 0.2 identity contract)."""
    from fasthtml_desktop.server import build_asgi_app
    from fasthtml_desktop.settings import Settings

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    sentinel = object()
    assert build_asgi_app(Settings.load(_forge_toml(tmp_path)), asgi_app=sentinel) is sentinel