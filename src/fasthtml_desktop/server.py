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


_FORGE_MOUNT = "/__forge"
_MOUNTED_MARK = "_fasthtml_desktop_framework_mounted"


def _framework_probe_app(settings: Settings):
    """Internal FastAPI sub-app providing health/version for startup握手 & runtime_bridge."""
    from fastapi import FastAPI

    probe = FastAPI(title="fasthtml-desktop-probe")

    @probe.get("/health")
    def _health():
        return {"status": "ok", "app": settings.project.name}

    @probe.get("/version")
    def _version():
        return {"build_id": settings.project.version, "framework": "fasthtml_desktop"}

    return probe


def _api_app(settings: Settings):
    """FastAPI JSON-API sub-app mounted at /api (OpenAPI / docs / health)."""
    from fastapi import FastAPI

    api = FastAPI(title=settings.project.name + " API", version=settings.project.version)

    @api.get("/health")
    def _api_health():
        return {"status": "ok", "app": settings.project.name}

    return api


def _mount_framework_capabilities(app: Any, settings: Settings) -> None:
    """Mount the framework's two internal sub-apps onto an ASGI app, idempotently.

    - ``/__forge`` : health/version probes (startup readiness + runtime_bridge)
    - ``/api``     : FastAPI JSON API + OpenAPI + docs (documented contract)

    Without this, the REAL `forge dev` flow (app.py passes its own FastHTML app)
    lost BOTH the readiness probe (startup timeout) and the documented /api
    OpenAPI surface. Only acts on real Starlette-style apps exposing mount();
    plain sentinels (tests) are left untouched. The mark keeps repeated build_asgi
    calls from double-mounting the same prefixes.
    """
    if getattr(app, _MOUNTED_MARK, False) or not hasattr(app, "mount"):
        return
    app.mount(_FORGE_MOUNT, _framework_probe_app(settings))
    app.mount(API_PREFIX, _api_app(settings))
    setattr(app, _MOUNTED_MARK, True)


def build_asgi_app(settings: Settings, *, asgi_app: Any = None) -> Any:
    """Build the ASGI app: FastHTML UI + mounted FastAPI sub-app.

    A caller-supplied ASGI app wins (same object returned); framework capabilities
    (health/version probes + /api OpenAPI) are mounted onto it so startup readiness
    and the documented REST surface both work in the real `forge dev` flow.
    Falls back to a FastAPI app when FastHTML is not installed (optional extra).
    """
    if asgi_app is not None:
        _mount_framework_capabilities(asgi_app, settings)
        return asgi_app

    try:
        from .ui import create_ui

        app, _rt = create_ui(settings.project.name)
        _mount_framework_capabilities(app, settings)
    except ImportError:  # pragma: no cover - FastHTML is an optional extra
        # No FastHTML: the API app itself becomes the root, probes still mounted.
        app = _api_app(settings)
        _mount_framework_capabilities(app, settings)

    return app


def start_background(
    asgi_app: Any,
    *,
    port: int,
    health_url: str,
    thread_name: str = "forge-server",
    deadline_ticks: int = 60,
) -> threading.Thread:
    """Run the ASGI app in a daemon uvicorn thread and wait for readiness.

    0.2.26: surface the server thread's own error instead of a blind 15-second
    wait. The old loop kept polling for ``deadline_ticks`` and then raised
    "本地服务未能在 ... 就绪" — which is exactly the message you get when the
    port is ALREADY IN USE: uvicorn dies in its daemon thread immediately
    (OSError EADDRINUSE), its traceback is lost, and the user waits 15 s to be
    told something unrelated. Electron's equivalent reports "address already
    in use" directly.

    The thread's exception is now captured; the readiness loop exits as soon
    as the thread has died and re-raises that cause.
    """
    import uvicorn

    died: list[BaseException] = []

    def _serve() -> None:
        try:
            uvicorn.run(asgi_app, host="127.0.0.1", port=port, reload=False)
        except BaseException as exc:  # noqa: BLE001 - recorded for the caller
            died.append(exc)

    thread = threading.Thread(target=_serve, daemon=True, name=thread_name)
    thread.start()
    for _ in range(deadline_ticks):
        if died:
            raise RuntimeError(f"本地服务启动失败（{port} 端口可能已被占用）: {died[0]}") from died[0]
        try:
            with urllib.request.urlopen(health_url, timeout=1) as resp:
                if resp.status == 200:
                    return thread
        except Exception:
            pass
        threading.Event().wait(0.25)
    if died:
        raise RuntimeError(f"本地服务启动失败（{port} 端口可能已被占用）: {died[0]}") from died[0]
    raise RuntimeError(f"本地服务未能在 {health_url} 就绪")


def serve(asgi_app: Any, *, port: int) -> None:
    """Headless blocking serve (CI / browser preview)."""
    import uvicorn

    uvicorn.run(asgi_app, host="127.0.0.1", port=port, reload=False)
