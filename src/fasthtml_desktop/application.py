# [adapted from kuailexiaozixin/PPX application.py (AGPL-3.0)]
# Source: https://github.com/kuailexiaozixin/PPX
#
# FastHTML-Desktop difference: the window loads a locally served FastHTML/FastAPI
# ASGI app (system WebView, no bundled Chromium) instead of a built Vue dist.
# ASGI/uvicorn concerns live in server.py; this module orchestrates lifecycle.
"""FastHTML-Desktop application lifecycle — PPX lifecycle + FastHTML/FastAPI serving."""

from __future__ import annotations

import logging
import os
import platform
import threading
from pathlib import Path
from typing import Any, Union

from . import server
from .bridge import Bridge, JavascriptAPI
from .instance import InstanceLock
from .plugin import Plugin, collect_commands, validate_plugin
from .services import SystemService
from .settings import Settings
from .storage import JsonStorage
from .desktop import runtime_bridge
from .update import ApplicationUpdater

import fasthtml_desktop.plugin as plugin_module

LOGGER = logging.getLogger(__name__)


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
    # 0.2.28：合并后必须再校验一次。
    # 0.2.8 把 validate() 挂进 as_window_kwargs()，但这里**随后覆盖**了
    # kw["min_size"]（显式几何参数优先于 chrome 字段）——真正进 pywebview 的
    # min_size 是调用方给的未校验值，0.2.8 的防线被绕过了。现在对合并后的最终
    # min_size 做与 WindowChrome.validate() 同口径的正数校验（显式 None 表示
    # 让 OS 决定，保留）。
    if kw.get("min_size") is not None:
        ms = kw["min_size"]
        ok = (
            isinstance(ms, (tuple, list)) and len(ms) == 2
            and all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in ms)
        )
        if not ok:
            raise ValueError(f"min_size 必须是两个正整数 (width, height)，得到 {ms!r}")
    return kw


# Core API capability groups (Tauri-style IPC allow-list).
#
# 0.2.41: the core API (system.*, window.*, storage.*, applicationUpdate.*) was
# registered UNCONDITIONALLY, so any JavaScript running in the window — which
# for an app that renders remote content, ads, or a third-party widget could be
# attacker-controlled — could reach system.openPath (launch an arbitrary
# executable/URL), write to storage, or drive the updater. Tauri 2.0 gates every
# IPC command behind an explicit capability; this is the same idea at group
# granularity.
#
# DEFAULT is None = allow everything, so existing apps are byte-for-byte
# unchanged. Passing ``core_api=["storage"]`` registers ONLY that group.
CORE_API_GROUPS: tuple[str, ...] = ("system", "window", "storage", "applicationUpdate")

# 0.2.42: key under which the window geometry is persisted (Tauri window-state).
# Kept in the same JsonStorage the app already has, so it travels with the app
# data directory and is covered by the existing atomic-write guarantees.
WINDOW_STATE_KEY = "__forge_window_state"

# Guard rails for a restored state. A value outside these bounds means the
# payload is corrupt or comes from a different machine — fall back to defaults
# instead of opening a zero-size or absurd window.
_WINDOW_MIN_SIDE = 120
_WINDOW_MAX_SIDE = 16384


class Application:
    def __init__(
        self,
        settings: Settings,
        asgi_app: Any = None,
        *,
        core_api: Any = None,
        plugins: Any = None,
    ) -> None:
        self.settings = settings
        self.asgi_app = asgi_app
        self.bridge = Bridge()
        self.window: Any = None
        # 0.2.43: plugins are validated BEFORE any core API is registered, so a
        # malformed plugin cannot leave a half-built application behind.
        self._plugins: list[Any] = []
        self._plugin_names: dict[str, Any] = {}
        _plugin_list = list(plugins) if plugins else []
        for plugin in _plugin_list:
            namespace = plugin_module.validate_plugin(plugin)
            if namespace in self._plugin_names:
                raise ValueError(
                    f"插件命名空间重复: {namespace!r}（同名的两个插件会把命令混进"
                    "同一个能力组，已拒绝）"
                )
            if namespace in CORE_API_GROUPS:
                raise ValueError(
                    f"插件名 {namespace!r} 与核心能力组同名，请换个名字"
                )
            self._plugin_names[namespace] = plugin
            self._plugins.append(plugin)
        # 0.2.41: validate the capability set at construction (fail fast),
        # rather than letting a typo silently disable nothing.
        # 0.2.44: when the caller did NOT pass core_api explicitly, the
        # declarative [capabilities] table in forge.toml is the source of
        # truth. The constructor override still wins when given (runtime
        # testing / one-off posture switches).
        if core_api is not None:
            allowed: frozenset[str] | None = frozenset(str(g).strip() for g in core_api)
        elif getattr(settings, "capabilities", None) is not None \
                and settings.capabilities.enabled is not None:
            allowed = frozenset(settings.capabilities.enabled)
        else:
            allowed = None
        if allowed is not None:
            known = set(CORE_API_GROUPS) | set(self._plugin_names)
            unknown = sorted(allowed - known)
            if unknown:
                raise ValueError(
                    f"未知 core_api 能力组 {unknown}；可用组："
                    f"{sorted(known)}"
                )
            self._core_api: set[str] | None = set(allowed)
        else:
            self._core_api = None          # None = no restriction (default)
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
        # 0.2.43: let each plugin contribute commands under its own namespace
        # (gated by the same capability mechanism) and run its setup hook.
        self._register_plugin_api()
        self._emit_lifecycle("startup")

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
            # 0.2.41: group gate (group = the dotted prefix). An empty
            # core_api=[] set disables ALL core APIs, leaving only business
            # @api_method methods — the locked-down posture.
            if self._core_api is not None and name.split(".", 1)[0] not in self._core_api:
                continue
            self.bridge.register(name, handler)

    def _register_plugin_api(self) -> None:
        """Register every plugin's commands under its namespaced capability group.

        0.2.43: this is the extension point that was missing — third-party code
        can now add an RPC surface without editing the framework. Gating is the
        SAME mechanism as the core API (0.2.41): the plugin name is simply one
        more capability group, so ``core_api=["storage", "tray"]`` enables the
        core storage group plus the ``tray`` plugin and nothing else.
        """
        for plugin in self._plugins:
            namespace = plugin_module.validate_plugin(plugin)
            plugin.setup(self)
            if self._core_api is not None and namespace not in self._core_api:
                continue
            for name, handler in plugin_module.collect_commands(plugin).items():
                # A duplicate here means a plugin claims a name the framework
                # already owns; Bridge.register raises with the name in it.
                self.bridge.register(name, handler)

    def _emit_lifecycle(self, event: str, *args: Any) -> None:
        """Forward a lifecycle event to every plugin. Never raises.

        ``shown``/``closing`` run inside pywebview's event dispatch, so a plugin
        exception must not reach the GUI loop (the 0.2.30 lesson). ``startup``
        also does not raise: construction has already succeeded and a plugin's
        post-setup nit should not make the app unlaunchable — it is logged.
        """
        for plugin in self._plugins:
            try:
                plugin.on_event(event, *args)
            except Exception:
                LOGGER.exception(
                    "插件 %r 在 %s 事件中失败（已忽略）", getattr(plugin, "name", plugin), event
                )

    @property
    def plugins(self) -> tuple[Any, ...]:
        """The registered plugins, in registration order (read-only view)."""
        return tuple(self._plugins)

    @property
    def plugin_names(self) -> tuple[str, ...]:
        """The registered plugin namespaces, in registration order."""
        return tuple(self._plugin_names)

    # --- ASGI / server: delegated to server.py (separation of concerns) -----------

    def build_asgi(self) -> Any:
        """Return the ASGI app (FastHTML UI + mounted FastAPI /api).

        Construction lives in :mod:`fasthtml_desktop.server`; Application only
        caches the result. Public API is unchanged.
        """
        self.asgi_app = server.build_asgi_app(self.settings, asgi_app=self.asgi_app)
        return self.asgi_app

    def _start_server(self) -> None:
        """Start uvicorn in a daemon thread and wait for readiness."""
        url = f"http://127.0.0.1:{self._port}{server.HEALTH_PATH}"
        self._server_thread = server.start_background(
            self.build_asgi(), port=self._port, health_url=url
        )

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
            # 0.2.42: restore the user's last geometry over the ratio defaults,
            # clamped to the current screen (Tauri window-state parity).
            self._restore_window_state(screen, window_kw)
            self.window = webview.create_window(
                title=self.settings.project.name,
                url=f"http://127.0.0.1:{self._port}",
                js_api=JavascriptAPI(self.bridge),
                **window_kw,
            )
            self.bridge.set_window(self.window)
            self.window.events.shown += self._on_shown
            self.window.events.shown += lambda *_: self._emit_lifecycle("shown")
            # 0.2.42: save the geometry as the user leaves it. `closing` is the
            # right hook: the window is still readable there; after `closed` the
            # backend may no longer report geometry.
            _closing = getattr(self.window.events, "closing", None)
            if _closing is not None:
                _closing += self._save_window_state
                _closing += lambda *_: self._emit_lifecycle("closing")
            # Host-side build-change reload (wesktop runtime_bridge)
            runtime_bridge.install_focus_poll(
                self.window, f"http://127.0.0.1:{self._port}/__forge/version"
            )
            webview.start(debug=dev, icon=icon)
        finally:
            self.instance_lock.release()

    def serve(self) -> None:
        """Headless mode: ASGI server only, no GUI (CI / browser preview)."""
        server.serve(self.build_asgi(), port=self._port)

    def mcp_server(self, *, role: str | None = None) -> Any:
        """Expose registered @api_method methods as FastMCP tools (role-filtered)."""
        from .mcp.server import build_mcp_server
        return build_mcp_server(self.settings, self.bridge.methods, role=role)

    def _on_shown(self, *_args: Any) -> None:
        """First-paint hook: initialise on-disk storage.

        0.2.30: never let storage initialisation kill the window. This callback
        runs inside pywebview's event dispatch, and initialize() touches the
        filesystem (mkdir + write), so a read-only profile, a full disk or a
        permission error would raise INTO the GUI event loop — which on some
        backends silently terminates the window the user is looking at. The
        app can still run: storage.get/set report their own per-call error.
        The failure is logged once, visibly.
        """
        try:
            self.storage.initialize()
        except Exception:
            LOGGER.exception("FastHTML-Desktop 存储初始化失败（窗口仍会继续运行）")

    # --- window state (0.2.42, Tauri window-state parity) --------------------

    def _read_window_state(self) -> dict[str, Any] | None:
        """Read the persisted geometry, or None when absent/unusable.

        0.2.42: geometry used to be derived from settings.window.*_ratio on every
        launch, so a user's resized window was forgotten on restart. This mirrors
        Tauri's window-state plugin: persist on close, restore on open, and never
        restore a nonsense value (corrupt payload / different machine).
        """
        try:
            raw = self.storage.get(WINDOW_STATE_KEY)
        except Exception:
            return None                     # unreadable store: defaults are fine
        if not isinstance(raw, dict):
            return None
        out: dict[str, Any] = {}
        for field in ("width", "height"):
            value = raw.get(field)
            if isinstance(value, bool) or not isinstance(value, int):
                return None
            if not (_WINDOW_MIN_SIDE <= value <= _WINDOW_MAX_SIDE):
                return None
            out[field] = value
        for field in ("x", "y"):
            value = raw.get(field)
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, int):
                return None
            out[field] = value
        out["maximized"] = bool(raw.get("maximized", False))
        return out

    def _restore_window_state(self, screen: Any, window_kw: dict[str, Any]) -> None:
        """Overlay a saved geometry onto *window_kw*, clamped to *screen*.

        A saved position that lands (partly) off-screen — a monitor was
        unplugged, or the resolution shrank — is discarded rather than opening
        the window somewhere the user cannot see. This is what Tauri does too.
        """
        state = self._read_window_state()
        if not state:
            return
        try:
            screen_w = int(getattr(screen, "width"))
            screen_h = int(getattr(screen, "height"))
        except (TypeError, ValueError):
            return
        if screen_w <= 0 or screen_h <= 0:
            return
        width = min(state["width"], max(_WINDOW_MIN_SIDE, screen_w))
        height = min(state["height"], max(_WINDOW_MIN_SIDE, screen_h))
        window_kw["width"] = width
        window_kw["height"] = height
        if "x" in state and "y" in state:
            # Keep the window REACHABLE: its left/top corner must sit inside the
            # screen (allowing a little negative for the off-screen taskbar),
            # and at least _WINDOW_MIN_SIDE of it must remain visible. The body
            # MAY cross the right/bottom edge — Tauri keeps such states; only a
            # fully invisible position is discarded.
            if 0 <= state["x"] <= max(screen_w - _WINDOW_MIN_SIDE, 0) \
                    and 0 <= state["y"] <= max(screen_h - _WINDOW_MIN_SIDE, 0):
                window_kw["x"] = state["x"]
                window_kw["y"] = state["y"]
        if state["maximized"]:
            window_kw["maximized"] = True
            window_kw["fullscreen"] = False   # maximized and fullscreen conflict

    def _save_window_state(self, *_args: Any) -> None:
        """Persist the live geometry. Never raises: closing must always succeed.

        0.2.41's core_api gate means storage.set may not even be registerable;
        the try/except also covers a read-only store and a backend that refuses
        to report geometry.
        """
        window = self.window
        if window is None:
            return
        try:
            state = {
                "width": int(window.width),
                "height": int(window.height),
                "x": int(window.x),
                "y": int(window.y),
                "maximized": bool(getattr(window, "maximized", False)),
            }
            self.storage.set(WINDOW_STATE_KEY, state)
        except Exception:
            LOGGER.debug("FastHTML-Desktop 窗口状态保存失败", exc_info=True)
