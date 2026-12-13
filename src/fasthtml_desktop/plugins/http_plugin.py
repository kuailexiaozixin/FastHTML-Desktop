"""Sixth official plugin: HTTP client (``http`` namespace, Tauri parity).

Before 0.2.69 the app's JavaScript had NO outbound-request capability of its
own — Tauri ships ``tauri-plugin-http`` for exactly this, and an app that
needs to talk to its own backend (or a third-party API) had to hand-roll a
Python round-trip through a business ``@api_method``.

This plugin is stdlib-only (``urllib``) and **scope-guarded**, following
Tauri's own stance that an HTTP capability must be opt-in per origin:

    HttpPlugin(scope=["https://api.example.com"])   # the app declares its origins
    http.request {method, url, headers?, body?, timeoutS?}
        -> {"status", "headers", "body"}

Safety properties (each pinned by a test):

* **deny-by-default scope** — with no scope configured, EVERY request is
  refused (with a message naming the fix); a request whose URL is outside the
  declared prefixes is refused BEFORE any network activity, so a compromised
  renderer cannot reach arbitrary origins;
* **prefix matching is boundary-aware** — ``https://api.example.com`` matches
  ``https://api.example.com/v1`` but NOT ``https://api.example.com.evil.com``
  (the classic prefix-suffix attack);
* **validation before transport** — method restricted to the standard verbs,
  URL must be absolute http/https with a host, body must be text/bytes,
  headers text→text, timeout a positive number ≤ 30 s;
* **HTTP error statuses are responses, not exceptions** — a 404 returns
  ``{"status": 404, ...}``; only transport failures (DNS, timeout, reset)
  become ``HTTP_FAILED``.

The opener is injected (``HttpPlugin(opener=...)``) so tests never touch the
network; the default is ``urllib.request.urlopen``.
"""
from __future__ import annotations

import urllib.error
import urllib.request
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

from ..bridge import BridgeError
from ..plugin import Plugin

_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
_DEFAULT_TIMEOUT_S = 10.0
_MAX_TIMEOUT_S = 30.0

# 0.2.151: response bodies are capped. ``http.request`` read the ENTIRE body
# into ONE JSON-RPC response — a scoped API returning a large payload made the
# host build an unbounded string (the same shape process.run had before
# 0.2.147). The transport validates everything before the network, but the
# RESPONSE side had no bound.
MAX_RESPONSE_BYTES = 1 * 1024 * 1024
_RESPONSE_CAP_MARKER = "...[响应已截断：超过 {n} 字节上限，仅保留首段]"


def _cap_body(raw: bytes | str, cap: int) -> str:
    text = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
    if len(text.encode("utf-8", "surrogateescape")) <= cap:
        return text
    return text[:cap] + _RESPONSE_CAP_MARKER.format(n=cap)


def _normalize_origin_prefix(prefix: str) -> str:
    """Lowercase scheme+host, strip a trailing slash; path kept as-is."""
    parts = urlsplit(prefix)
    netloc = parts.netloc.lower()
    origin = f"{parts.scheme.lower()}://{netloc}{parts.path.rstrip('/')}"
    return origin


def _in_scope(url: str, prefixes: list[str]) -> bool:
    """Boundary-aware prefix match on (scheme, host, path).

    ``https://api.example.com`` matches ``https://api.example.com/v1`` but not
    ``https://api.example.com.evil.com`` — the character after the prefix must
    be end-of-string or one of ``/ ? #``.
    """
    norm_url = _normalize_origin_prefix(url)
    for prefix in prefixes:
        norm = _normalize_origin_prefix(prefix)
        if norm_url == norm:
            return True
        if norm_url.startswith(norm) and len(norm_url) > len(norm) \
                and norm_url[len(norm)] in "/?#":
            return True
    return False


class HttpPlugin(Plugin):
    """A scope-guarded HTTP client for the UI (stdlib urllib transport)."""

    name = "http"

    def __init__(
        self,
        scope: list[str] | None = None,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self._scope: list[str] = list(scope or [])
        self._opener = opener or urllib.request.urlopen

    # --- Plugin protocol --------------------------------------------------------------

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        return {"request": self._request, "capability": self._capability}

    # --- commands -----------------------------------------------------------------------

    def _capability(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return {
            "available": True,
            "transport": "urllib",
            "scope": list(self._scope),
            "scoped": bool(self._scope),
        }

    def _request(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        method = kwargs.get("method", args[0] if args else None)
        url = kwargs.get("url", args[1] if len(args) > 1 else None)
        headers = kwargs.get("headers")
        body = kwargs.get("body")
        timeout_s = kwargs.get("timeoutS", kwargs.get("timeout_s"))

        # --- validation (before ANY transport) --------------------------------------
        if not isinstance(method, str) or method.upper() not in _METHODS:
            raise BridgeError(
                "INVALID_PARAMS",
                f"method 必须是 {'/'.join(sorted(_METHODS))} 之一，得到 {method!r}",
            )
        method = method.upper()
        if not isinstance(url, str) or not url.strip():
            raise BridgeError("INVALID_PARAMS", f"url 必须是非空字符串，得到 {url!r}")
        url = url.strip()
        parts = urlsplit(url)
        if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
            raise BridgeError(
                "INVALID_PARAMS",
                f"url 必须是带主机的绝对 http/https 地址，得到 {url!r}",
            )
        if not self._scope:
            raise BridgeError(
                "INVALID_PARAMS",
                "http 插件未配置 scope（默认拒绝全部）：请在构造 HttpPlugin(scope=[...]) "
                "时声明允许的 URL 前缀，例如 ['https://api.example.com']",
            )
        if not _in_scope(url, self._scope):
            raise BridgeError(
                "INVALID_PARAMS",
                f"url 不在允许的 scope 内：{url!r}（scope={self._scope!r}）",
            )
        body_bytes: bytes | None = None
        if body is not None:
            if isinstance(body, str):
                body_bytes = body.encode("utf-8")
            elif isinstance(body, (bytes, bytearray)):
                body_bytes = bytes(body)
            else:
                raise BridgeError(
                    "INVALID_PARAMS",
                    f"body 必须是字符串、bytes 或 null，得到 {type(body).__name__}",
                )
        clean_headers: dict[str, str] = {}
        if headers is not None:
            if not isinstance(headers, Mapping):
                raise BridgeError(
                    "INVALID_PARAMS",
                    f"headers 必须是 {{名称: 值}} 映射，得到 {type(headers).__name__}",
                )
            for key, value in headers.items():
                if not isinstance(key, str) or not isinstance(value, str):
                    raise BridgeError(
                        "INVALID_PARAMS",
                        f"headers 的名称和值都必须是字符串，得到 {key!r}: {value!r}",
                    )
                clean_headers[key] = value
        timeout = _DEFAULT_TIMEOUT_S
        if timeout_s is not None:
            if isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)):
                raise BridgeError(
                    "INVALID_PARAMS", f"timeoutS 必须是数字，得到 {timeout_s!r}")
            timeout = float(timeout_s)
            if not (0 < timeout <= _MAX_TIMEOUT_S):
                raise BridgeError(
                    "INVALID_PARAMS",
                    f"timeoutS 必须在 (0, {_MAX_TIMEOUT_S:g}] 内，得到 {timeout_s!r}",
                )

        # --- transport ---------------------------------------------------------------
        request = urllib.request.Request(
            url, data=body_bytes, headers=clean_headers, method=method)
        try:
            with self._opener(request, timeout=timeout) as response:
                raw = response.read()
                status = getattr(response, "status", 200)
                resp_headers = dict(response.headers.items()) \
                    if getattr(response, "headers", None) is not None else {}
        except urllib.error.HTTPError as exc:
            # A 4xx/5xx is a RESPONSE, not a transport failure.
            try:
                raw = exc.read()
            except Exception:
                raw = b""
            status = exc.code
            resp_headers = dict(exc.headers.items()) if exc.headers else {}
        except Exception as exc:
            raise BridgeError(
                "HTTP_FAILED", f"HTTP 请求失败（{method} {url}）: {exc}"
            ) from exc
        return {
            "status": int(status),
            "headers": resp_headers,
            "body": _cap_body(raw, MAX_RESPONSE_BYTES),
        }