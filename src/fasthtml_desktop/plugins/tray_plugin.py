"""Tenth official plugin: system tray (``tray`` namespace).

Before 0.2.77 the framework had no tray capability — Tauri ships
``tauri-plugin-tray-icon`` for exactly this, and an app that wants a
stay-resident icon (a sync agent, a clipboard manager, a media remote) had
to shell out to a helper process.

A real tray icon needs an OS-level notification-area host, which cannot be
stdlib-only, so — like ``shortcut`` (0.2.60) and ``signing`` (0.2.70) — this
plugin rides an **optional** dependency:

    pip install 'fasthtml-desktop[tray]'   # pystray (+ Pillow, its own dep)

The contract, mirroring those stations exactly:

* the backend is probed lazily; missing => ``available: False`` and every
  mutating command refuses with ``TRAY_BACKEND_MISSING`` NAMING the extra —
  never an import crash at app startup;
* ``capability`` and the commands share ONE probe (0.2.59's rule), so a
  plugin that reports available can never then fail to create;
* the icon runs on a daemon thread (pystray's ``run()`` blocks) and is
  removed on the ``closing`` lifecycle event (0.2.53) and by ``exit`` — no
  ghost icon outliving the app;
* menu-item activations emit through the bridge (primary window) and never
  raise into pystray's thread (0.2.30's discipline).

Commands:

    tray.capability                       -> {"available", "backend"}
    tray.create {iconPath?, tooltip?, menu?: [{label, event}]} -> {"created": true}
    tray.remove                           -> {"removed": bool}
    tray.exists                           -> bool
    tray.setTooltip {tooltip}             -> {"tooltip": str}
    tray.setVisible {visible}             -> {"visible": bool}

``iconPath`` defaults to the project's ``logo.png`` asset; an explicit path
must resolve INSIDE the project root (0.2.71's confinement discipline).
``menu`` items emit their ``event`` with ``{"label": ...}`` on activation.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin

_TRAY_INSTALL = "pip install 'fasthtml-desktop[tray]'（或 pip install pystray）"


class TrayPlugin(Plugin):
    """A system-tray icon (pystray backend, optional dependency)."""

    name = "tray"

    def __init__(self) -> None:
        self._app: Any = None
        self._icon: Any = None
        self._lock = threading.RLock()

    # --- Plugin protocol --------------------------------------------------------------

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        return {
            "capability": self._capability,
            "create": self._create,
            "remove": self._remove,
            "exists": self._exists,
            "setTooltip": self._set_tooltip,
            "setVisible": self._set_visible,
        }

    def on_event(self, event: str, *args: Any) -> None:
        if event == "closing":
            self._teardown()

    # --- plumbing ------------------------------------------------------------------------

    @staticmethod
    def _probe() -> Any:
        """The pystray Icon class, or None (one probe for capability + commands)."""
        try:
            import pystray
        except Exception:
            return None
        factory = getattr(pystray, "Icon", None)
        return factory if factory is not None else None

    def _require_backend(self) -> Any:
        backend = self._probe()
        if backend is None:
            raise BridgeError(
                "TRAY_BACKEND_MISSING",
                f"托盘后端不可用（缺 pystray 可选依赖）：{_TRAY_INSTALL}",
            )
        return backend

    def _teardown(self) -> None:
        with self._lock:
            icon, self._icon = self._icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass

    def _fire(self, event: str, label: str) -> None:
        """Emit from pystray's thread. Never raises (0.2.30's discipline)."""
        try:
            if self._app is not None:
                self._app.bridge.emit(event, {"label": label})
        except Exception:
            pass

    # --- commands --------------------------------------------------------------------------

    def _capability(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        available = self._probe() is not None
        return {"available": available, "backend": "pystray" if available else ""}

    def _create(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        backend = self._require_backend()
        settings = getattr(self._app, "settings", None)
        if settings is None:
            raise BridgeError("INTERNAL_ERROR", "tray 插件尚未 setup（未挂载到 Application）")

        tooltip = kwargs.get("tooltip", "")
        if tooltip is None:
            tooltip = ""
        if not isinstance(tooltip, str):
            raise BridgeError("INVALID_PARAMS", f"tooltip 必须是字符串，得到 {tooltip!r}")

        menu_spec = kwargs.get("menu") or []
        if not isinstance(menu_spec, list):
            raise BridgeError("INVALID_PARAMS", f"menu 必须是数组，得到 {type(menu_spec).__name__}")
        menu_items = []
        for index, item in enumerate(menu_spec):
            if not isinstance(item, Mapping):
                raise BridgeError("INVALID_PARAMS", f"menu[{index}] 必须是 {{label, event}} 对象")
            label, event = item.get("label"), item.get("event")
            if not isinstance(label, str) or not label.strip():
                raise BridgeError("INVALID_PARAMS", f"menu[{index}].label 必须是非空字符串")
            if not isinstance(event, str) or not event.strip():
                raise BridgeError("INVALID_PARAMS", f"menu[{index}].event 必须是非空字符串")

            def _make_action(lbl=label.strip(), ev=event.strip()):
                def _action(icon, item_obj):
                    self._fire(ev, lbl)
                return _action

            import pystray
            menu_items.append(pystray.MenuItem(label.strip(), _make_action()))

        icon_path_raw = kwargs.get("iconPath")
        image = self._load_image(icon_path_raw, settings, backend)

        with self._lock:
            if self._icon is not None:
                raise BridgeError(
                    "INVALID_PARAMS",
                    "托盘图标已存在（请先 tray.remove 再 tray.create）",
                )
            import pystray
            menu = pystray.Menu(*menu_items) if menu_items else None
            icon = backend("fasthtml-desktop", image, tooltip or None, menu)
            icon.daemon = True
            self._icon = icon
            try:
                threading.Thread(target=icon.run, daemon=True,
                                 name="fasthtml-tray").start()
            except Exception as exc:
                self._icon = None
                raise BridgeError("INTERNAL_ERROR", f"托盘图标启动失败: {exc}") from exc
            return {"created": True}

    def _load_image(self, icon_path_raw: Any, settings: Any, backend: Any) -> Any:
        """Load the tray image (PIL), defaulting to the project logo.png."""
        from PIL import Image

        if icon_path_raw is None:
            default = Path(settings.asset_dir) / "logo.png"
            if default.is_file():
                return Image.open(default)
            # No logo yet: a plain 64x64 glyph so create() still works.
            return Image.new("RGBA", (64, 64), (128, 128, 128, 255))
        if not isinstance(icon_path_raw, str) or not icon_path_raw.strip():
            raise BridgeError("INVALID_PARAMS", f"iconPath 必须是非空字符串，得到 {icon_path_raw!r}")
        project_root = Path(settings.config_path).resolve().parent
        candidate = Path(icon_path_raw).expanduser()
        if not candidate.is_absolute():
            candidate = project_root / candidate
        resolved = candidate.resolve()
        if not resolved.is_relative_to(project_root):
            raise BridgeError(
                "INVALID_PARAMS",
                f"iconPath 必须位于项目目录内：{icon_path_raw!r}（解析为 {resolved}）",
            )
        if not resolved.is_file():
            raise BridgeError("INVALID_PARAMS", f"iconPath 不存在：{resolved}")
        return Image.open(resolved)

    def _remove(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        existed = self._icon is not None
        self._teardown()
        return {"removed": existed}

    def _exists(self, *args: Any, **kwargs: Any) -> bool:
        return self._icon is not None

    def _set_tooltip(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        tooltip = kwargs.get("tooltip", args[0] if args else None)
        if not isinstance(tooltip, str):
            raise BridgeError("INVALID_PARAMS", f"tooltip 必须是字符串，得到 {tooltip!r}")
        if self._icon is None:
            raise BridgeError("INVALID_PARAMS", "托盘图标不存在（请先 tray.create）")
        self._icon.title = tooltip
        return {"tooltip": tooltip}

    def _set_visible(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        visible = kwargs.get("visible", args[0] if args else None)
        if not isinstance(visible, bool):
            raise BridgeError("INVALID_PARAMS", f"visible 必须是布尔值，得到 {visible!r}")
        if self._icon is None:
            raise BridgeError("INVALID_PARAMS", "托盘图标不存在（请先 tray.create）")
        self._icon.visible = visible
        return {"visible": bool(self._icon.visible)}