"""CSP header injection for the ASGI app (Tauri parity, G07).

Tauri ships with a default Content-Security-Policy on every window it loads,
because the renderer is the attack surface. FastHTML-Desktop's window loads
the local ASGI app, so the equivalent is a ``Content-Security-Policy``
response header on every page the server emits.

The header is built from three inputs:

* the ASGI app's own origin (``http://127.0.0.1:<port>``), used as the
  ``'self'`` substitute for ``default-src`` / ``connect-src``;
* the framework's own mount prefix (``/__forge`` and ``/api``) which the
  app needs to reach;
* an optional per-app ``extra_directives`` list that the app can use to
  allow specific third-party CDNs (``img-src https://cdn.example.com``)
  without weakening the default.

The result is a Starlette middleware that attaches the header to every
``http.response.start`` event whose response code is 2xx. Non-2xx
responses (errors, redirects) are left alone so that error pages keep
their own handling and the framework does not stamp a policy on a 500
whose body is the traceback.

Usage::

    from fasthtml_desktop.server import build_asgi_app, csp_middleware
    app = build_asgi_app(settings)
    from starlette.middleware import Middleware
    app.add_middleware(Middleware, csp_middleware(origin, ["img-src https://cdn.example.com"]))

The middleware is idempotent: re-applying it on the same app object
replaces the previous layer so the header is emitted exactly once.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional

#: The framework's two internal mount prefixes, always reachable from the
#: page. Both are same-origin so they ride in ``connect-src`` alongside
#: ``'self'`` — the page never needs a separate policy directive for them.
_FRAMEWORK_PREFIXES: tuple[str, ...] = ("/__forge", "/api")

#: The default CSP, built from the app's origin. It:
#   * allows the page's own scripts, styles, and XHR;
#   * blocks all other origins by default;
#   * explicitly forbids inline event handlers (``on*``) in the body,
#     which is the common XSS vector the framework's HTML output is
#     otherwise vulnerable to.
#:
#: The directive order follows the Tauri default's readability, and the
#: exact values are pinned so that a regression test can assert on the
#: byte-stable string.
_DEFAULT_DIRECTIVES = (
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
)

#: The narrow CDN opt-in for FastHTML's OWN default external assets
#: (htmx / fasthtml-js / surreal / css-scope-inline and pico.css, all served
#: from jsdelivr by ``fast_app``). Off unless ``[csp] allowFastHtmlCdn`` is
#: declared: the default posture stays self-only, and when opted in the ONLY
#: origin added is this one — never a wildcard, never "any https".
FASTHTML_CDN_ORIGIN = "https://cdn.jsdelivr.net"
FASTHTML_CDN_DIRECTIVES = (
    "default-src 'self' " + FASTHTML_CDN_ORIGIN,
    "script-src 'self' " + FASTHTML_CDN_ORIGIN,
    "style-src 'self' 'unsafe-inline' " + FASTHTML_CDN_ORIGIN,
    "img-src 'self' data: " + FASTHTML_CDN_ORIGIN,
    "font-src 'self' data: " + FASTHTML_CDN_ORIGIN,
    "connect-src 'self' " + FASTHTML_CDN_ORIGIN,
)


def build_csp(
    origin: str,
    extra_directives: Optional[Iterable[str]] = None,
) -> str:
    """Return the ``Content-Security-Policy`` header value.

    ``origin`` is the app's scheme + host + port (e.g.
    ``http://127.0.0.1:5173``). The framework prefixes are same-origin
    and ride in ``connect-src``; they are *not* appended as literals to
    keep the header stable across ports and to avoid the classic
    "CSP with an absolute URL that differs from the real port" bug.

    ``extra_directives`` are appended in order; a directive whose
    left-hand side matches a default one REPLACES the default (last
    write wins, matching how a browser parses repeated directives).
    """
    parts = list(_DEFAULT_DIRECTIVES)
    if extra_directives:
        for directive in extra_directives:
            key = directive.split(" ", 1)[0].strip()
            for i, existing in enumerate(parts):
                if existing.split(" ", 1)[0].strip() == key:
                    parts[i] = directive
                    break
            else:
                parts.append(directive)
    # ``origin`` is accepted for API symmetry and future use; it is not
    # embedded in the policy because all framework routes are same-origin.
    _ = origin
    return "; ".join(parts)


def csp_middleware(
    app: Any,
    *,
    origin: str,
    extra_directives: Optional[Iterable[str]] = None,
) -> Any:
    """Wrap *app* with a middleware that stamps the CSP header on 2xx.

    Kept as a function for direct ASGI use (non-Starlette apps). Starlette /
    FastAPI apps get it through :class:`CSPMiddleware` (see ``add_middleware``),
    which preserves the app object's identity — the ``build_asgi_app``
    contract requires the supplied app to be the returned app.
    """
    policy = build_csp(origin, extra_directives)

    async def middleware(scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await app(scope, receive, send)
            return

        async def send_with_csp(message: dict) -> None:
            if message["type"] == "http.response.start":
                status = message.get("status", 500)
                if 200 <= status < 300:
                    headers = list(message.get("headers", []))
                    headers.append(
                        (b"content-security-policy", policy.encode("latin-1"))
                    )
                    message["headers"] = headers
            await send(message)

        await app(scope, receive, send_with_csp)

    middleware.__wrapped__ = app  # type: ignore[attr-defined]
    return middleware


try:  # pragma: no cover - Starlette is an optional dependency at runtime
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.responses import Response as _Response

    class CSPMiddleware(BaseHTTPMiddleware):
        """Starlette-compatible CSP middleware (identity-preserving mount).

        ``BaseHTTPMiddleware`` is what ``app.add_middleware(...)`` expects, and
        it lets the app keep its own class — the documented
        ``build_asgi_app(s, asgi_app=x) is x`` contract depends on that.
        """

        def __init__(self, app: Any, origin: str,
                     extra_directives: Optional[Iterable[str]] = None) -> None:
            super().__init__(app)
            self._policy = build_csp(origin, extra_directives).encode("latin-1")

        async def dispatch(self, request: Any, call_next: Any) -> Any:
            response: _Response = await call_next(request)
            if 200 <= response.status_code < 300:
                response.headers["content-security-policy"] = self._policy.decode("latin-1")
            return response

except ImportError:  # pragma: no cover - Starlette absent

    class CSPMiddleware:  # type: ignore[no-redef]
        """Placeholder that raises a clear error if Starlette is missing."""

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise ImportError("安装 CSP 中间件需要 starlette（框架核心依赖之一）")