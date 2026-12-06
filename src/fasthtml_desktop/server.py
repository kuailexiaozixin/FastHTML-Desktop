"""HTTP/ASGI serving layer for FastHTML-Desktop.

[refactor] Extracted verbatim from Application.build_asgi()/_start_server()/serve()
so Application focuses on lifecycle orchestration. FastHTML (server-rendered UI,
root) and FastAPI (JSON API + OpenAPI, mounted at /api) COEXIST here — both are
Starlette-based. No public API changed: Application delegates to these helpers.
"""
from __future__ import annotations

import threading
import urllib.request
from typing import Any

from .settings import Settings

HEALTH_PATH = "/__forge/health"
VERSION_PATH = "/__forge/version"
API_PREFIX = "/api"


def build_asgi_app(settings: Settings, *, asgi_app: Any = None) -> Any:
    """Build the ASGI app: FastHTML UI + mounted FastAPI sub-app.

    A caller-supplied ASGI app wins. Falls back to a bare FastAPI app when
    FastHTML is not installed (optional extra).
    """
    if asgi_app is not None:
        return asgi_app

    from fastapi import FastAPI

    api = FastAPI(title=settings.project.name + " API", version=settings.project.version)

    @api.get("/health")
    def _api_health():
        return {"status": "ok", "app": settings.project.name}

    try:
        from .ui import create_ui

        app, rt = create_ui(settings.project.name)
        app.mount(API_PREFIX, api)

        @rt(HEALTH_PATH)
        def _health():
            return {"status": "ok", "app": settings.project.name}

        @rt(VERSION_PATH)
        def _version():
            return {"build_id": settings.project.version, "framework": "fasthtml_desktop"}
    except ImportError:  # pragma: no cover - FastHTML is an optional extra
        app = api

        @app.get(HEALTH_PATH)
        def _health():
            return {"status": "ok", "app": settings.project.name}

        @app.get(VERSION_PATH)
        def _version():
            return {"build_id": settings.project.version, "framework": "fasthtml_desktop"}

    return app


def start_background(
    asgi_app: Any,
    *,
    port: int,
    health_url: str,
    thread_name: str = "forge-server",
    deadline_ticks: int = 60,
) -> threading.Thread:
    """Run the ASGI app in a daemon uvicorn thread and wait for readiness."""
    import uvicorn

    def _serve() -> None:
        uvicorn.run(asgi_app, host="127.0.0.1", port=port, reload=False)

    thread = threading.Thread(target=_serve, daemon=True, name=thread_name)
    thread.start()
    for _ in range(deadline_ticks):
        try:
            with urllib.request.urlopen(health_url, timeout=1) as resp:
                if resp.status == 200:
                    return thread
        except Exception:
            pass
        threading.Event().wait(0.25)
    raise RuntimeError(f"本地服务未能在 {health_url} 就绪")


def serve(asgi_app: Any, *, port: int) -> None:
    """Headless blocking serve (CI / browser preview)."""
    import uvicorn

    uvicorn.run(asgi_app, host="127.0.0.1", port=port, reload=False)
