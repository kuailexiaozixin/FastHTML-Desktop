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
from .instance_guard_plugin import find_instance_guard
from .plugin import Plugin, collect_commands, validate_plugin
from .services import SystemService
from .settings import Settings
from .storage import JsonStorage
from .desktop import runtime_bridge
from .update import ApplicationUpdater
# 0.2.45: window-state persistence moved to its own module (god-object split,
# G05). The thin delegates _restore_window_state / _save_window_state stay on
# Application so the public surface is unchanged; the logic is in window_state.
from . import window_state as _window_state
from .window_state import WindowStateManager, WINDOW_STATE_KEY
# 0.2.46: core-API registry and lifecycle dispatch also moved to their own
# modules (god-object split G05 slice 2/3). Application keeps only thin
# delegates; the logic is in core_api.py / lifecycle.py.
from . import core_api as _core_api
from . import lifecycle as _lifecycle
# 0.2.47: run/serve moved to runners.py (god-object split G05 slice 3/3);
# Application.run / serve / _start_server are now one-line delegates.
from . import runners as _runners
# 0.2.49: multi-window registry (Tauri parity, G04). `self.window` is now a
# read-only alias for the registry's PRIMARY window, so single-window apps and
# every pre-0.2.49 reader keep working unchanged.
from .windows import PRIMARY_LABEL, WindowRegistry
# 0.2.61: the core API (0.2.41) is registered as ordinary first-party plugins
# ("everything is a plugin"); core_api.py stays the single source of truth for
# the fully-qualified command set, and plugins/core.py carries the registration.
from .plugins import core as _core_plugins
# 0.2.52: per-window capability gating (Tauri's per-window capabilities). The
# global set comes from `core_api`/`[capabilities]`; per-window entries narrow
# it. A bridge without a registry behaves exactly as 0.2.41/0.2.44.
from .capabilities import CapabilityRegistry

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
# 0.2.45: the key itself and all the save/restore logic moved to window_state.py
# (god-object split, G05); this re-export keeps the import path stable for
# existing tests and docs.
WINDOW_STATE_KEY = _window_state.WINDOW_STATE_KEY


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
        # 0.2.133: the framework's own FastHTML page surface (see ui()/ui_pages
        # and _ensure_default_fasthtml_page below). Empty by default: the
        # identity page is only installed when the app registers none of its own.
        self._ui_router: Any = None
        self._ui_paths: set[str] = set()
        self._ui_pages: list[dict[str, str]] = []
        self._default_page_done = False
        # 0.2.49: the multi-window registry (G04). `self.window` is kept as a
        # property alias for the PRIMARY window below, so pre-0.2.49 readers
        # (and every existing app) keep working; new code can address extra
        # windows by label through open_window().
        # NOTE: no `self.window = None` here — `window` is now a property whose
        # setter needs `_windows`, and an empty registry already reads None.
        self._windows: WindowRegistry = WindowRegistry()
        # 0.2.49: let the bridge route events by window label (multi-window, G04).
        # `emit()` without a label still resolves to the primary — the
        # historical single-window behaviour.
        self.bridge.set_window_registry(self._windows)
        # 0.2.131: a previous boot's verified update may be staged for install
        # (``download.installed`` + the relaunch marker). Read it into memory;
        # a corrupt marker logs and reads as absent — never blocks startup.
        self.staged_relaunch: dict[str, Any] | None = None
        try:
            from .update.relaunch import read_staged

            self.staged_relaunch = read_staged(settings.download_dir)
        except Exception:
            LOGGER.warning("FastHTML-Desktop relaunch 标记不可读（按无待安装更新处理）",
                           exc_info=True)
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
        self.instance_lock = self._create_instance_lock(settings)
        self.storage = JsonStorage(settings.app_data_dir / settings.storage.filename)
        # 0.2.45: the window-state manager is constructed here (not in run()) so
        # that tests / headless use can reach it without booting a window.
        # 0.2.89: per-label managers cached alongside; the primary keeps the
        # historical ``_window_state_manager`` attribute and storage key.
        self._window_state_managers: dict[str, WindowStateManager] = {}
        self._window_state_manager: WindowStateManager = self.window_state_manager(PRIMARY_LABEL)
        self.system = SystemService(settings, lambda: self._windows.primary)
        # 0.2.50: the same registry lets the window.* API address windows by
        # label (an empty label still resolves to the primary).
        self.system.set_window_registry(self._windows)
        # 0.2.92: geometry write-through persistence (window.setSize/Position
        # persist immediately, not only on close).
        self.system.set_geometry_persister(self.window_state_manager)
        # 0.2.93: get_app_info reports the live plugin names.
        self.system.set_plugins_provider(lambda: list(self.plugin_names))
        # 0.2.52: and lets the capability gate narrow per window. The global
        # set is the one resolved above from core_api / [capabilities]; a
        # per-window entry REPLACES it for that label (the only way to narrow).
        self._capability_registry: CapabilityRegistry = CapabilityRegistry(
            None if self._core_api is None else frozenset(self._core_api)
        )
        self.bridge.set_capability_registry(self._capability_registry)
        # Vendored from PPX: application self-update via Bridge RPCs.
        # 0.2.110: progress still flows through the historical callback;
        # lifecycle events (download.cancelled) now flow through on_event
        # — both land on the same applicationUpdate.* namespace so a JS
        # listener sees one coherent event stream.
        self.application_updater = ApplicationUpdater(
            settings,
            lambda progress: self.bridge.emit("applicationUpdate.progress", progress),
            on_event=lambda event, payload: self.bridge.emit(
                f"applicationUpdate.{event}", payload),
        )
        self._server_thread: threading.Thread | None = None
        self._port = settings.development.port
        # 0.2.61: build the core plugins (no registration yet — that happens in
        # the unified path below, third-party and core alike).
        self._register_core_api()
        # 0.2.43's extension point; 0.2.61 unified the core API into it — the
        # four core plugins flow through the SAME body, so they are gated,
        # validated, and dispatched identically to third-party ones.
        self._register_plugin_api()
        self._emit_lifecycle("startup")

    # --- window (0.2.49 multi-window, G04) -----------------------------------
    # `self.window` used to be a plain attribute; it is now a property aliasing
    # the registry's PRIMARY window. Assignment (app.window = w) sets the
    # primary, which is exactly what the pre-0.2.49 runners.py does and what
    # existing apps/tests rely on.

    @property
    def window(self) -> Any:
        return self._windows.primary

    @window.setter
    def window(self, value: Any) -> None:
        if value is None:
            primary = self._windows.primary_label
            if primary is not None:
                self._windows.remove(primary)
            return
        primary = self._windows.primary_label
        if primary is not None and self._windows.get(primary) is value:
            return
        self._windows.add(value, label=PRIMARY_LABEL, primary=True)

    def open_window(self, handle: Any, *, label: str = "") -> str:
        """Register an ADDITIONAL window and return its label (0.2.49, G04).

        The handle is opaque (``webview.create_window(...)``'s return value);
        registered windows are addressable by ``window.<cmd>(window="<label>")``
        and receive events via ``bridge.emit(event, data, window="<label>")``.
        Windows opened before the primary exist (empty primary) become it
        automatically — the same contract the single-window flow relies on.

        0.2.89: the window's ``closing`` event (when the backend exposes one)
        also persists its geometry under its own label — the per-label twin
        of the primary's runners hook (restoring is the caller's job: pass
        the label to :meth:`window_state_manager` / :meth:`_restore_window_state`
        when building that window's kwargs, before ``create_window``).
        """
        resolved = self._windows.add(handle, label=label)
        try:
            closing = getattr(getattr(handle, "events", None), "closing", None)
            if closing is not None:
                closing += lambda *_args, _label=resolved: self._save_window_state(label=_label)
        except Exception:
            pass    # a handle without a usable events surface just skips persistence
        return resolved

    @classmethod
    def from_config(cls, path: Union[str, Path] = "forge.toml", asgi_app: Any = None) -> "Application":
        return cls(Settings.load(path), asgi_app=asgi_app)

    def register_api(self, api: object) -> "Application":
        self.bridge.register_api(api)
        return self

    def bind_reactive_provider(self, name: str, *, window: str | None = None) -> Any:
        """Wire reactive provider *name*'s updates to this app's bridge (0.2.122).

        After binding, every non-empty ``update()`` on that provider emits the
        fresh tree as bridge event ``sdui.<name>`` (payload = the tree dict),
        optionally routed to one window *label* — the gpui ``cx.notify()``
        redraw, expressed in this framework's ownerless-delivery terms: the
        binding holds state, the app ships trees. Returns the provider.
        Unknown names raise ``ValueError`` listing what is registered;
        re-binding replaces the previous sink.
        """
        from .sdui import get_reactive_provider, list_reactive_providers

        provider = get_reactive_provider(name)
        if provider is None:
            raise ValueError(
                f"未注册的 reactive provider: {name!r}"
                f"（已注册：{list_reactive_providers()}）")

        def _emit(tree: dict[str, Any]) -> None:
            if window:
                self.bridge.emit(f"sdui.{name}", tree, window=window)
            else:
                self.bridge.emit(f"sdui.{name}", tree)

        provider.set_on_change(_emit)
        return provider

    def reactive_tree(self, name: str) -> dict[str, Any]:
        """The CURRENT tree of reactive provider *name* (0.2.123).

        The initial-fetch half of the R2 contract: expose this from your own
        ``@api_method`` (or serve it directly) so ``forge.sdui(name, render,
        fetch)`` in the page gets its first tree without a dump round-trip.
        Unknown names raise ``ValueError`` listing what is registered.
        """
        from .sdui import get_reactive_provider, list_reactive_providers

        provider = get_reactive_provider(name)
        if provider is None:
            raise ValueError(
                f"未注册的 reactive provider: {name!r}"
                f"（已注册：{list_reactive_providers()}）")
        return provider.tree()

    def consume_staged_relaunch(self) -> dict[str, Any] | None:
        """Take (and clear) the staged update found at startup (0.2.131).

        Returns the marker payload once — ``{downloadPath, name, manifest,
        stagedAt}`` — clearing both the in-memory copy and the on-disk
        marker, so a second boot never re-offers the same update. ``None``
        when nothing is staged (or it was already consumed).
        """
        staged = self.staged_relaunch
        self.staged_relaunch = None
        try:
            from .update.relaunch import clear_staged

            clear_staged(self.settings.download_dir)
        except Exception:
            LOGGER.debug("FastHTML-Desktop relaunch 标记清除失败（内存副本已清）",
                         exc_info=True)
        return staged

    def _create_instance_lock(self, settings: Any) -> Any:
        """Create the single-instance lock via the selected guard (0.2.74).

        ``[packaging] instanceGuard`` selects the guard plugin; the built-in
        ``default`` reproduces the historical ``InstanceLock`` exactly. An
        unknown name fails construction listing the available guards.
        """
        guard_name = str(getattr(getattr(settings, "packaging", None), "instance_guard", "") or "")
        guard = find_instance_guard(guard_name or None)
        return guard.create_lock(settings.app_data_dir / ".instance.lock")

    def _build_core_plugins(self) -> list[Any]:
        """Instantiate the four first-party core plugins (0.2.61).

        They are ORDINARY plugins over the same services the core API used:
        the handler bodies are unchanged, only the registration path moved.
        The command lists come from ``core_api.build_core_api_registry`` — the
        single source of truth since 0.2.46 — split by prefix, so the two can
        never drift apart (a test pins that the split reproduces the registry
        exactly).
        """
        registry = _core_api.build_core_api_registry(
            system=self.system,
            storage=self.storage,
            application_updater=self.application_updater,
        )
        by_prefix: dict[str, dict[str, Any]] = {t.name: {} for t in _core_plugins.CORE_PLUGIN_TYPES}
        for full_name, handler in registry.items():
            namespace, _, bare = full_name.partition(".")
            target = by_prefix.get(namespace)
            if target is None:
                raise ValueError(f"核心命令 {full_name!r} 的名字空间不在核心插件集内")
            target[bare] = handler
        plugins: list[Any] = []
        for kind in _core_plugins.CORE_PLUGIN_TYPES:
            plugin = kind()
            plugin._COMMANDS = tuple(by_prefix[kind.name].items())
            plugins.append(plugin)
        return plugins

    def _register_core_api(self) -> None:
        """Register the core API — now as first-party plugins (0.2.61).

        Kept as the entry point the constructor calls (and the structure tests
        inspect), but the dict of handlers is no longer registered here: the
        registry builder in :mod:`core_api` stays the single source of truth,
        and each command reaches the bridge through its plugin, exactly like a
        third-party one.
        """
        self._core_plugins = self._build_core_plugins()

    def _register_plugin_api(self) -> None:
        """Register every plugin's commands under its namespaced capability group.

        0.2.43's extension point; 0.2.61 unified the core API into it — the
        four core plugins are handed to the same body, so they are gated,
        validated, and dispatched identically to third-party ones. Gating is
        the 0.2.41 mechanism (a group name is a dotted prefix): ``core_api=[]``
        disables everything, ``core_api=["storage"]`` registers only that group.
        """
        for plugin in getattr(self, "_core_plugins", []) + self._plugins:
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

        0.2.46: the no-raise contract and the per-plugin try/except moved to
        lifecycle.py (god-object split, G05 slice 2/3); this is a thin
        delegate so the Application surface is unchanged.
        """
        _lifecycle.dispatch(self._plugins, event, *args)

    def _emit_window_lifecycle(self, event: str, label: str) -> None:
        """Forward a WINDOW lifecycle event to every plugin (0.2.53).

        The label is the window's registry label (0.2.49), so a plugin can tell
        WHICH window changed. Same no-raise contract: this runs inside
        pywebview's event dispatch.
        """
        _lifecycle.dispatch(self._plugins, event, label)

    def _emit_bridge_ready(self) -> None:
        """Emit the Python-side bridge readiness signal (0.2.141).

        The DOM ``pywebviewready`` event only proves ``window.pywebview.api``
        exists; the page still cannot tell whether the bridge behind it is
        assembled. Emitting ``bridge.ready`` on ``shown`` closes that gap.
        Fire-and-forget: a window tearing down must never raise into the event
        loop (the 0.2.30/0.2.31 emit discipline).
        """
        try:
            self.bridge.emit('bridge.ready', self.bridge.readiness())
        except Exception:
            pass

    @property
    def plugins(self) -> tuple[Any, ...]:
        """The THIRD-PARTY plugins, in registration order (read-only view)."""
        return tuple(self._plugins)

    @property
    def core_plugins(self) -> tuple[Any, ...]:
        """The four first-party core plugins (0.2.61, "everything is a plugin").

        Read-only view so an app can inspect the built-ins alongside its own
        ``plugins`` — one place answers "what can this app do".
        """
        return tuple(getattr(self, "_core_plugins", []))

    @property
    def plugin_names(self) -> tuple[str, ...]:
        """The registered third-party plugin namespaces, in registration order."""
        return tuple(self._plugin_names)

    # --- ASGI / server: delegated to server.py (separation of concerns) -----------

    def build_asgi(self) -> Any:
        """Return the ASGI app (FastHTML UI + mounted FastAPI /api).

        Construction lives in :mod:`fasthtml_desktop.server`; Application only
        caches the result. Public API is unchanged.

        0.2.133: the framework's own FastHTML identity page is installed here
        when (and only when) the app has registered no ``/`` page of its own.
        """
        self._materialise_ui()
        try:
            self._ensure_default_fasthtml_page()
        except Exception:
            LOGGER.debug("FastHTML 默认身份页安装失败（不阻断 ASGI 构建）",
                         exc_info=True)
        return self.asgi_app

    def _materialise_ui(self) -> None:
        """Create/capture the served FastHTML app exactly once (0.2.133).

        The FastHTML app is created here (when the caller supplied none) and
        its router captured, so :meth:`ui` pages always land on the app that
        is actually served — never on an orphaned second one. Deliberately
        does NOT install the default identity page: a user page registered
        through :meth:`ui` must win ``/`` before the default is considered.
        """
        if self._ui_router is None and self.asgi_app is None:
            from .ui import create_ui

            self.asgi_app, self._ui_router = create_ui(
                self.settings.project.name)
        self.asgi_app = server.build_asgi_app(
            self.settings, asgi_app=self.asgi_app)
        if self._ui_router is None and hasattr(self.asgi_app, "rt"):
            self._ui_router = self.asgi_app.rt

    # --- FastHTML surface (0.2.133): the namesake core made first-class -----------

    @property
    def ui_router(self) -> Any:
        """The FastHTML router of THIS app's served UI (built if needed).

        0.2.133: before this, mounting a page meant reaching into
        ``create_ui()`` by hand (or hoping the app instance you built was the
        one being served); the framework now exposes its own surface.
        ``build_asgi()`` materialises it, so this is always the router of the
        app actually served. Raises ``ValueError`` when the app's ASGI app is
        a caller-supplied non-FastHTML app (no router to give).

        Prefer :meth:`ui` (it also guards duplicates); the raw router stays
        available for advanced use.
        """
        self._materialise_ui()
        if self._ui_router is None:
            raise ValueError(
                "本应用未使用框架的 FastHTML 界面 app（传入了自定义 asgi_app），"
                "ui_router 不可用——请不要传 asgi_app（框架建 FastHTML app），"
                "或直接对你传入的 app 注册路由。")
        return self._ui_router

    def ui(self, name: str, path: str = "/") -> Any:
        """Register a FastHTML page at *path*; returns its route decorator.

        One call per path; a duplicate *path* is refused by name (0.2.133) —
        the silent last-wins overwrite is exactly what this codebase refuses
        everywhere else. Usage::

            @app.ui("index")
            def index(): ...          # '/' by default
        """
        if not isinstance(path, str) or not path.startswith("/") or not path.strip():
            raise ValueError(f"页面路径必须是以 / 开头的非空字符串，得到 {path!r}")
        registered = getattr(self, "_ui_paths", set())
        if path in registered:
            raise ValueError(f"页面路径已注册: {path}（重复注册会覆盖上一个，已拒绝）")
        rt = self.ui_router
        try:
            decorator = rt(path)
        except Exception:
            decorator = rt
        registered.add(path)
        self._ui_pages.append({"name": name, "path": path})

        def _wrap(fn):
            decorator(fn)
            return fn

        return _wrap

    @property
    def ui_pages(self) -> list[dict[str, str]]:
        """The framework's registered FastHTML pages (name + path), in order."""
        return list(self._ui_pages)

    def _ensure_default_fasthtml_page(self) -> None:
        """Register the framework's own FastHTML identity page — once (0.2.133).

        A fresh app that mounts no page of its own must still serve a real
        FastHTML-rendered identity page at ``/`` (the core made visible),
        instead of a bare API-probe surface. An app registering its own
        ``/`` page wins: the default is installed only when ``/`` is free —
        checked against BOTH this registry and the served app's live route
        table (a template-supplied ``@rt("/")`` must never be shadowed).

        Re-entry safe: ``ui()`` reaches back through ``build_asgi()``, so the
        done-flag is set BEFORE registering.
        """
        if getattr(self, "_default_page_done", False):
            return
        self._default_page_done = True

        try:
            from fasthtml.common import A, Div, H1, P
        except ImportError:  # pragma: no cover - core dependency since 0.2.132
            return

        if "/" in self._ui_paths:
            return
        routes = getattr(self.asgi_app, "routes", None) or []
        if any(getattr(r, "path", None) == "/" for r in routes):
            return

        @self.ui("framework-home")
        def _framework_home():
            return Div(
                H1(self.settings.project.name or "FastHTML-Desktop"),
                P("Powered by FastHTML-Desktop — PyWebView + FastHTML + "
                  "FastAPI + FastMCP + PyInstaller."),
                P("This window renders through FastHTML; the bridge script "
                  "(window.forge) is injected by fast_app's headers."),
                P("Framework pages registered here:",
                  *(A(f"{p['path']}", href=p["path"],
                     style="margin-right:12px") for p in self.ui_pages)),
            )

    def _start_server(self) -> None:
        """Start uvicorn in a daemon thread and wait for readiness.

        0.2.47: a thin delegate to runners.start_server_background; the
        URL / thread bookkeeping moved out of the application object.
        """
        _runners.start_server_background(self)

    # --- run ----------------------------------------------------------------

    def run(self, *, dev: bool = False, chrome: Any = None, icon: str | None = None) -> None:
        # 0.2.47: the whole window-assembly body moved to runners.create_window;
        # Application.run keeps only the single-instance acquire/release that
        # must span the entire run, plus the delegate call.
        import webview
        if self.settings.application.single_instance:
            self.instance_lock.acquire()
        try:
            _runners.create_window(self, webview, dev=dev, chrome=chrome, icon=icon)
        finally:
            self.instance_lock.release()

    def serve(self) -> None:
        """Headless mode: ASGI server only, no GUI (CI / browser preview).

        0.2.47: a thin delegate to runners.serve_forever.
        """
        _runners.serve_forever(self)

    def mcp_server(self, *, role: str | None = None) -> Any:
        """Expose registered @api_method methods as FastMCP tools (role-filtered).

        0.2.143: an absent runtime role falls back to the declarative
        ``[mcp] role`` (None = the historical runtime-only path).
        """
        from .mcp.server import build_mcp_server
        resolved = role if role is not None else getattr(
            getattr(self.settings, "mcp", None), "role", None)
        return build_mcp_server(self.settings, self.bridge.methods, role=resolved)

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

    # --- window state (0.2.42 Tauri window-state parity; 0.2.45 moved to
    # --- window_state.py as part of the god-object split, G05) ---------------

    def window_state_manager(self, label: str = PRIMARY_LABEL) -> WindowStateManager:
        """The geometry manager for *label* (0.2.89; cached per label).

        The primary (``"main"``, or an empty label) returns the historical
        manager with the historical storage key; every other label gets its
        own manager/key, created on first use.
        """
        key = (label or PRIMARY_LABEL).strip() or PRIMARY_LABEL
        manager = self._window_state_managers.get(key)
        if manager is None:
            manager = _window_state.create_manager(self.storage, label=key)
            self._window_state_managers[key] = manager
            if key == PRIMARY_LABEL:
                self._window_state_manager = manager
        return manager

    def _restore_window_state(self, screen: Any, window_kw: dict[str, Any],
                               label: str = PRIMARY_LABEL,
                               screens: Optional[list[Any]] = None) -> None:
        """Overlay the user's saved geometry over the ratio defaults.

        0.2.45: the 0.2.42 read/write logic now lives in
        :class:`fasthtml_desktop.window_state.WindowStateManager` (its own
        module, testable without an ``Application``); this method is a
        thin delegate so ``Application``'s surface is unchanged.
        0.2.89: *label* selects that window's own persisted geometry.
        0.2.112: *screens* (when supplied) is the full monitor list, so a
        window parked on a secondary monitor re-opens there.
        """
        self.window_state_manager(label).restore(screen, window_kw, screens=screens)

    def _save_window_state(self, *_args: Any, label: str = PRIMARY_LABEL) -> None:
        """Persist the live geometry on window close. Never raises.

        0.2.45: delegates to :class:`WindowStateManager.save`; the no-raise
        contract (closing must always succeed, ``window=None`` / failing
        geometry / read-only store all swallowed) is documented there.
        0.2.89: *label* selects which window's geometry to persist (the
        primary resolves through ``self.window`` exactly as before).
        """
        handle = self.window if label == PRIMARY_LABEL else self._windows.get(label)
        self.window_state_manager(label).save(handle)
