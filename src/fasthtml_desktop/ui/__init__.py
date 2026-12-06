# [composed from fasthtml-desktop skill: integration-patterns.md + pywebview-shell.md]"""
# """Optional FastHTML UI helpers and the canonical main.py shell.
# 
# FastHTML is server-rendered (no static HTML on disk), so the native window
# loads the local ASGI URL. These helpers are thin; they wrap fasthtml.common.
# 
"""FastHTML UI integration helpers."""

from __future__ import annotations

from typing import Any


def create_ui(title: str = "FastHTML-Desktop", *, headers: tuple[Any, ...] = ()) -> tuple[Any, Any]:
    """Create a FastHTML app + router with the pywebview bridge bootstrap script.

    Usage::

        app, rt = create_ui("My App")

        @rt("/")
        def index():
            return Div(H1("Hello"))
    """
    from fasthtml.common import Script, fast_app

    bridge_script = Script(
        """
        window.forge = {
          call(method, params){
            return window.pywebview.api.call(method, params || {}, undefined);
          }
        };
        """
    )
    return fast_app(title=title, hdrs=(bridge_script, *headers))


def find_free_port(start: int = 5001, end: int = 6000) -> int:
    """Pick a free localhost port (from fasthtml-desktop integration notes)."""
    import socket

    for port in range(start, end):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("未找到可用端口")
