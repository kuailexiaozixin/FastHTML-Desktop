# [adapted from kuailexiaozixin/PPX application.py (AGPL-3.0)]
# Source: https://github.com/kuailexiaozixin/PPX
# 
# FastHTML-Desktop difference: the window loads a locally served FastHTML/FastAPI ASGI
# app (system WebView, no bundled Chromium) instead of a built Vue dist. The
# uvicorn thread + daemon exit pattern follows the fasthtml-desktop skill's
# battle-tested integration notes.
# 
"""FastHTML-Desktop application lifecycle — PPX lifecycle + FastHTML/FastAPI serving."""

from __future__ import annotations

import mimetypes
import os
import platform
import threading
import urllib.request
from pathlib import Path
from typing import Any, Callable, Union

from .bridge import Bridge, JavascriptAPI
from .instance import InstanceLock
from .services import SystemService
from .settings import Settings
from .storage import JsonStorage
from .desktop import runtime_bridge
from .update import ApplicationUpdater


def build_window_kwargs(
    width: int,
    height: int,
    *,
    chrome: Any = None,
    min_size: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Merge geometry with an optional advanced WindowChrome.

    Explicit geometry arguments win over chrome fields so the app's
    WindowSettings stays authoritative; chrome supplies modern knobs
    (frameless/transparent/zoomable/easy_drag/...).
    """
    from .desktop.window_chrome import WindowChrome

    c: WindowChrome = chrome or WindowChrome()
    kw: dict[str, Any] = c.as_window_kwargs()
    kw["width"] = width
    kw["height"] = height
    if min_size is not None:
        kw["min_size"] = min_size
    return kw


class Application:
    def __init__(self, settings: Settings, asgi_app: Any = None) -> None:
        self.settings = settings
        self.asgi_app = asgi_app
        self.bridge = Bridge()
        self.window: Any = None
        self.instance_lock = InstanceLock(settings.app_data_dir / ".instance.lock")
        self.storage = JsonStorage(settings.app_data_dir / settings.storage.filename)
        self.system = SystemService(settings, lambda: self.window)
        # Vendored from PPX: application self-update via Bridge RPCs.
        self.application_updater = ApplicationUpdater(
            settings, lambda progress: self.bridge.emit("applicationUpdate.progress", progress)
        )
        self._server_thread: threading.Thread | None = None
        self._port = settings.development.port
        self._register_core_api()

    @classmethod
    def from_config(cls, path: Union[str, Path] = "forge.toml", asgi_app: Any = None) -> "Application":
        return cls(Settings.load(path), asgi_app=asgi_app)

    def register_api(self, api: object) -> "Application":
        self.bridge.register_api(api)
        return self

    def _register_core_api(self) -> None:
        methods = {
            "system.getAppInfo": self.system.get_app_info,
            "system.getOwner": self.system.get_owner,
            "system.openPath": self.system.open_path,
            "system.openFileDialog": self.system.open_file_dialog,
            "system.saveFileDialog": self.system.save_file_dialog,
            "system.selectDirectory": self.system.select_directory,
            "window.getState": self.system.get_window_state,
            "window.minimize": self.system.minimize_window,
            "window.maximize": self.system.maximize_window,
            "window.restore": self.system.restore_window,
            "window.toggleFullscreen": self.system.toggle_fullscreen,
            "window.close": self.system.close_window,
            "storage.get": self.storage.get,
            "storage.set": self.storage.set,
            "storage.delete": self.storage.delete,
            "applicationUpdate.check": self.application_updater.check,
            "applicationUpdate.download": self.application_updater.download,
            "applicationUpdate.cancel": self.application_updater.cancel,
        }
        for name, handler in methods.items():
            self.bridge.register(name, handler)

    # --- ASGI / server (FastHTML-Desktop addition) ---------------------------------

    def build_asgi(self) -> Any:
        """Return the ASGI app: FastHTML UI + a mounted FastAPI sub-app.

        FastHTML and FastAPI are compatible (both Starlette-based) and COEXIST:
        FastHTML serves server-rendered pages at the root, while a FastAPI
        sub-app mounted at ``/api`` provides JSON APIs / OpenAPI / docs.
        Framework health/version live at the root. A caller-supplied ASGI app
        still wins. If FastHTML is absent, fall back to a bare FastAPI app.
        """
        if self.asgi_app is not None:
            return self.asgi_app

        from fastapi import FastAPI

        api = FastAPI(title=self.settings.project.name + " API",
                      version=self.settings.project.version)
        # Endpoints that belong to the HTTP/API layer live on the FastAPI sub-app.
        @api.get("/health")
        def _api_health():
            return {"status": "ok", "app": self.settings.project.name}

        try:
            from .ui import create_ui

            app, rt = create_ui(self.settings.project.name)
            app.mount("/api", api)  # FastAPI coexists with FastHTML

            @rt("/__forge/health")
            def _health():
                return {"status": "ok", "app": self.settings.project.name}

            @rt("/__forge/version")
            def _version():
                return {"build_id": self.settings.project.version,
                        "framework": "fasthtml_desktop"}
        except ImportError:  # pragma: no cover - FastHTML is an optional extra
            app = api
            @app.get("/__forge/health")
            def _health():
                return {"status": "ok", "app": self.settings.project.name}

            @app.get("/__forge/version")
            def _version():
                return {"build_id": self.settings.project.version,
                        "framework": "fasthtml_desktop"}

        self.asgi_app = app
        return app

    def _start_server(self) -> None:
        """Start uvicorn in a daemon thread and wait for readiness."""
        import uvicorn

        def _serve() -> None:
            uvicorn.run(self.build_asgi(), host="127.0.0.1", port=self._port, reload=False)

        self._server_thread = threading.Thread(target=_serve, daemon=True, name="forge-server")
        self._server_thread.start()
        url = f"http://127.0.0.1:{self._port}/__forge/health"
        deadline_ticks = 60
        for _ in range(deadline_ticks):
            try:
                with urllib.request.urlopen(url, timeout=1) as resp:
                    if resp.status == 200:
                        return
            except Exception:
                pass
            threading.Event().wait(0.25)
        raise RuntimeError(f"本地服务未能在 {url} 就绪")

    # --- run ----------------------------------------------------------------

    def run(self, *, dev: bool = False, chrome: Any = None, icon: str | None = None) -> None:
        if platform.system() == "Linux" and self.settings.window.software_rendering:
            os.environ.setdefault("WEBKIT_DISABLE_COMPOSITING_MODE", "1")
            os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")

        import webview

        if self.settings.application.single_instance:
            self.instance_lock.acquire()

        try:
            self._start_server()
            screen = webview.screens[0]
            width = int(screen.width * self.settings.window.width_ratio)
            height = int(screen.height * self.settings.window.height_ratio)
            window_kw = build_window_kwargs(
                width, height,
                chrome=chrome,
                min_size=(int(width * self.settings.window.min_width_ratio),
                          int(height * self.settings.window.min_height_ratio)),
            )
            # WindowSettings (PPX-derived) stays authoritative for the flags it owns.
            window_kw["resizable"] = self.settings.window.resizable
            window_kw["fullscreen"] = self.settings.window.fullscreen
            window_kw["on_top"] = self.settings.window.always_on_top
            window_kw["confirm_close"] = self.settings.window.confirm_close
            window_kw["background_color"] = self.settings.window.background_color
            self.window = webview.create_window(
                title=self.settings.project.name,
                url=f"http://127.0.0.1:{self._port}",
                js_api=JavascriptAPI(self.bridge),
                **window_kw,
            )
            self.bridge.set_window(self.window)
            self.window.events.shown += self._on_shown
            # Host-side build-change reload (wesktop runtime_bridge)
            runtime_bridge.install_focus_poll(
                self.window, f"http://127.0.0.1:{self._port}/__forge/version"
            )
            webview.start(debug=dev, icon=icon)
        finally:
            self.instance_lock.release()

    def serve(self) -> None:
        """Headless mode: ASGI server only, no GUI (CI / browser preview)."""
        import uvicorn
        uvicorn.run(self.build_asgi(), host="127.0.0.1", port=self._port, reload=False)

    def mcp_server(self, *, role: str | None = None) -> Any:
        """Expose registered @api_method methods as FastMCP tools (role-filtered)."""
        from .mcp.server import build_mcp_server
        return build_mcp_server(self.settings, self.bridge._methods, role=role)

    def _on_shown(self, *_args: Any) -> None:
        self.storage.initialize()
