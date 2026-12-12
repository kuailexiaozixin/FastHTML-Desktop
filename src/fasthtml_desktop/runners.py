"""Run-loop orchestration: window creation + server lifecycle + headless serve.

Extracted from ``Application`` in 0.2.47 as the final slice of the G05
god-object split. Before this module, the ~50-line body of
``Application.run`` (Linux env vars, single-instance acquire/release, screen
ratio → window kwargs, the 0.2.42 window-state overlay, window creation,
the shown/closing event wiring, the focus-poll install, and
``webview.start``) lived inline in application.py, and ``serve`` /
``_start_server`` added three more methods around the ASGI lifecycle.

Now:
  * ``start_server_background(app)``     — the daemon-thread uvicorn start;
  * ``serve_forever(app)``              — headless ASGI-only mode;
  * ``create_window(app, webview, *, dev, chrome, icon)`` — the full window
    assembly (geometry, chrome flags, 0.2.42 restore, create_window, event
    wiring, focus poll, webview.start) as a single, testable function.

``Application`` keeps only the one-line delegates ``run`` / ``serve`` /
``_start_server``, so its public surface is byte-for-byte unchanged. This is
what lets application.py drop to a thin orchestrator: build → configure →
run, with every concrete step living in a module named after that step.
"""
from __future__ import annotations

import os
import platform
from typing import Any

from . import server


def start_server_background(app: Any) -> None:
    """Start uvicorn in a daemon thread and wait for readiness.

    Equivalent to the old ``Application._start_server``; the result is
    cached on ``app._server_thread``.
    """
    url = f"http://127.0.0.1:{app._port}{server.HEALTH_PATH}"
    app._server_thread = server.start_background(
        app.build_asgi(), port=app._port, health_url=url
    )


def serve_forever(app: Any) -> None:
    """Headless mode: ASGI server only, no GUI (CI / browser preview)."""
    server.serve(app.build_asgi(), port=app._port)


def create_window(app: Any, webview: Any, *, dev: bool = False,
                  chrome: Any = None, icon: str | None = None) -> None:
    """Assemble and start the native window.  Equivalent to the old
    ``Application.run`` body (minus the single-instance acquire/release,
    which the caller owns because it must span the whole run)."""
    if platform.system() == "Linux" and app.settings.window.software_rendering:
        os.environ.setdefault("WEBKIT_DISABLE_COMPOSITING_MODE", "1")
        os.environ.setdefault("WEBKIT_DISABLE_DMABUF_RENDERER", "1")

    start_server_background(app)
    from . import application as _application
    screen = webview.screens[0]
    width = int(screen.width * app.settings.window.width_ratio)
    height = int(screen.height * app.settings.window.height_ratio)
    window_kw = _application.build_window_kwargs(
        width, height,
        chrome=chrome,
        min_size=(int(width * app.settings.window.min_width_ratio),
                  int(height * app.settings.window.min_height_ratio)),
    )
    # WindowSettings (PPX-derived) stays authoritative for the flags it owns.
    window_kw["resizable"] = app.settings.window.resizable
    window_kw["fullscreen"] = app.settings.window.fullscreen
    window_kw["on_top"] = app.settings.window.always_on_top
    window_kw["confirm_close"] = app.settings.window.confirm_close
    window_kw["background_color"] = app.settings.window.background_color
    # 0.2.42: restore the user's last geometry over the ratio defaults,
    # clamped to the current screen (Tauri window-state parity).
    # 0.2.112: pass the FULL screen list, so a window parked on a secondary
    # monitor re-opens there instead of losing its position to the
    # primary-screen reachability rule.
    app._restore_window_state(screen, window_kw,
                              screens=list(getattr(webview, "screens", None) or []) or None)
    app.window = webview.create_window(
        title=app.settings.project.name,
        url=f"http://127.0.0.1:{app._port}",
        js_api=_application.JavascriptAPI(app.bridge),
        **window_kw,
    )
    app.bridge.set_window(app.window)
    app.window.events.shown += app._on_shown
    app.window.events.shown += lambda *_: app._emit_lifecycle("shown")
    # 0.2.141: tell the PAGE that the Python bridge itself is ready. The DOM
    # pywebviewready event only proves window.pywebview.api exists; this says
    # the bridge has its window and its method set is assembled. It rides the
    # same shown event (fire-and-forget — a closing window must not crash this).
    app.window.events.shown += lambda *_: app._emit_bridge_ready()
    # 0.2.53: the window lifecycle events (minimized/maximized/restored/resized)
    # are forwarded to plugins with the window's label, as Tauri's plugins get.
    # The handle carries no label of its own, so the registry's primary label
    # (the window being created here) is passed explicitly.
    from .lifecycle import attach_window_events
    from .windows import PRIMARY_LABEL
    attach_window_events(app.window, app._emit_window_lifecycle, label=PRIMARY_LABEL)
    # 0.2.42: save the geometry as the user leaves it. `closing` is the
    # right hook: the window is still readable there; after `closed` the
    # backend may no longer report geometry.
    _closing = getattr(app.window.events, "closing", None)
    if _closing is not None:
        _closing += app._save_window_state
        _closing += lambda *_: app._emit_lifecycle("closing")
    # Host-side build-change reload (wesktop runtime_bridge)
    from .desktop import runtime_bridge
    runtime_bridge.install_focus_poll(
        app.window, f"http://127.0.0.1:{app._port}/__forge/version"
    )
    webview.start(debug=dev, icon=icon)