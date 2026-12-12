# [vendored from kuailexiaozixin/PPX (AGPL-3.0)] Adapted: package renamed ppx_py -> fasthtml_desktop; attribution preserved.
# Source: https://github.com/kuailexiaozixin/PPX
"""Built-in operating-system APIs."""

from __future__ import annotations

import getpass
import os
import platform
import subprocess
import webbrowser
from pathlib import Path
from typing import Any, Callable, Optional

from ..bridge import BridgeError
from ..settings import Settings


def _normalize_file_types(file_types: Any) -> tuple[str, ...]:
    """Normalise the ``file_types`` dialog argument to a tuple of filter strings.

    0.2.19: the old code did ``tuple(file_types or [...])``. A **string**
    argument — the natural call ``open_file_dialog(file_types="Images (*.png)")`` —
    is turned by ``tuple()`` into a tuple of its INDIVIDUAL CHARACTERS
    (21 one-char entries for that string), which pywebview then forwards to the
    native dialog as the filter list: the dialog is unusable. A str is now
    wrapped in a 1-tuple; a list/tuple is passed through; None/empty keeps the
    default filter; anything else raises a diagnosable BridgeError.
    """
    if not file_types:
        return ("All files (*.*)",)
    if isinstance(file_types, str):
        return (file_types,)
    if isinstance(file_types, (list, tuple)):
        values = tuple(str(v) for v in file_types if v)
        return values or ("All files (*.*)",)
    raise BridgeError(
        "INVALID_PARAMS",
        "file_types 必须是字符串或字符串列表，例如 'Images (*.png)' 或 ['Images (*.png)', 'Docs (*.pdf)']",
    )


def _geometry_dimension(value: Any, field: str, minimum: int, maximum: int) -> int:
    """Validate a window width/height (0.2.91): strict int within bounds.

    Mirrors ``window_state.read``'s discipline exactly (bool is not an int;
    the bounds are the restore guard rails), so a size written here is a
    size ``restore`` will accept.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise BridgeError("INVALID_PARAMS", f"{field} 必须是整数，得到 {value!r}")
    if not (minimum <= value <= maximum):
        raise BridgeError("INVALID_PARAMS", f"{field} 必须在 [{minimum}, {maximum}] 内，得到 {value}")
    return value


def _geometry_position(value: Any, field: str) -> int:
    """Validate a window x/y (0.2.91): any int within a sanity magnitude.

    Negative coordinates are legitimate (multi-monitor layouts); the cap
    is a sanity bound against absurd values, not a screen clamp — the
    window itself may legitimately cross edges.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise BridgeError("INVALID_PARAMS", f"{field} 必须是整数，得到 {value!r}")
    if abs(value) > 100000:
        raise BridgeError("INVALID_PARAMS", f"{field} 超出合理范围（|v| <= 100000），得到 {value}")
    return value


class SystemService:
    def __init__(self, settings: Settings, window: Callable[[], Any]) -> None:
        self.settings = settings
        self._window = window
        # 0.2.50: absent until Application installs it; while None, only the
        # primary window is addressable (the pre-0.2.49 behaviour).
        self._window_registry: Any = None
        # 0.2.92: write-through persistence provider, installed by Application
        # (label -> WindowStateManager). Absent => geometry writes report
        # persisted=False (the resize/move still happens).
        self._geometry_persister: Any = None
        # 0.2.93: plugin-names provider for get_app_info, installed by
        # Application. Absent => plugins reports [] (the service cannot see
        # the Application's plugin list on its own).
        self._plugins_provider: Any = None

    def get_app_info(self) -> dict[str, Any]:
        """App identity plus runtime shape (0.2.93 enrichment).

        The historical keys (``name`` / ``version`` / ``frameworkVersion``)
        are unchanged; three additive keys report the live shape:
        ``windows`` (registered window count), ``windowLabels`` (their
        labels, primary first when present) and ``plugins`` (the registered
        third-party plugin namespaces, via the installed provider).
        """
        registry = getattr(self, "_window_registry", None)
        if registry is not None:
            labels = list(registry.labels())
            primary_label = registry.primary_label
            if primary_label and primary_label in labels:
                labels.remove(primary_label)
                labels.insert(0, primary_label)
            window_count = len(labels)
            window_labels = labels
        else:
            has_window = self._window() is not None
            window_count = 1 if has_window else 0
            if has_window:
                from ..windows import PRIMARY_LABEL
                window_labels = [PRIMARY_LABEL]
            else:
                window_labels = []
        plugins: list[str] = []
        if self._plugins_provider is not None:
            try:
                plugins = list(self._plugins_provider())
            except Exception:
                plugins = []
        return {
            "name": self.settings.project.name,
            "version": self.settings.project.version,
            "frameworkVersion": self.settings.framework.python,
            "windows": window_count,
            "windowLabels": window_labels,
            "plugins": plugins,
        }

    @staticmethod
    def get_owner() -> str:
        return getpass.getuser()

    @staticmethod
    def open_path(path: str) -> bool:
        if not isinstance(path, str) or not path.strip():
            raise BridgeError("INVALID_PARAMS", "path 必须是非空路径或网址")
        if path.startswith(("http://", "https://")):
            return bool(webbrowser.open(path))
        # 0.2.0 安全修复：拒绝路径穿越与 Windows shell 元字符。
        # 1) 归一化后若出现 ".." 段说明参数试图逃出版本化 app data 目录
        #    （storage 目录是用户可写面，恶意配置/参数可拼 ../../Windows/... 之类）；
        # 2) Windows 上 os.startfile 内部走 ShellExecute 命令行构造，
        #    参数含引号/重定向符时可能被解释执行 ⇒ 用白名单拒绝 shell 元字符；
        # 3) 非 http/https/file 的 URI scheme（javascript:/data: 等）拒绝，只放行本地路径。
        # 先剥掉 scheme 再判 scheme：避免 urlsplit 把 Windows 盘符 "C:\..." 误判成
        # scheme="c" 而误报「不支持的 scheme」。
        local = path
        from urllib.parse import urlsplit, unquote
        from urllib.request import url2pathname
        try:
            split = urlsplit(path)
        except ValueError as exc:
            raise BridgeError("INVALID_PARAMS", f"无法解析路径: {exc}") from exc
        # 裸 URI（无:// 分隔）才做 scheme 白名单：javascript:/data: 等被拒，
        # 而 "C:\..."（urlsplit 误判 scheme="c"）与 "file://..." 已在本分支被识别。
        # "://" in path 判据避免误伤合法 Windows 盘符路径。
        if "://" in path and split.scheme not in ("http", "https", "file"):
            raise BridgeError("INVALID_PARAMS", "path 只支持 http/https 网址或本地文件路径")
        # 裸 scheme（javascript:/data:）单独拒：它们没有 "://" 但 urlsplit 能判出非白名单
        # scheme，而 Windows 盘符 "c:" 的 scheme="c" 与本地相对路径不在此列。
        if "://" not in path and split.scheme and split.scheme not in ("http", "https", "file"):
            # 放行 Windows 盘符：C:\、D:/ 等单字母 scheme 是合法本地路径
            if len(split.scheme) > 1:
                raise BridgeError("INVALID_PARAMS", "path 只支持 http/https 网址或本地文件路径")
        # 0.2.17：file:// URI 必须用 urlsplit().path + unquote + url2pathname 还原。
        # 0.2.0 的裸剥前缀（path[len("file://"):]）把规范的
        # `file:///C:/Temp/x` 变成 `/C:/Temp/x`，在 Windows 上被 Path() 归一化为
        # `\C:\Temp\x`——一个既非绝对也非相对的坏路径，os.startfile 一定失败
        # （"系统找不到指定的路径"）。url2pathname 负责把 URI 的 path 段正确地
        # 折回当前平台的本机路径（Windows 去掉前导"/"、POSIX 原样）。
        if path.startswith("file://"):
            local = url2pathname(unquote(split.path))
        candidate = str(Path(local).expanduser())
        normalized = Path(os.path.normpath(candidate))
        if ".." in normalized.parts:
            raise BridgeError("INVALID_PARAMS", "路径包含目录穿越（..），已拒绝")
        system = platform.system()
        if system == "Windows":
            # Windows 路径安全字符白名单：字母数字 / 点 _ - 空格 反斜杠 冒号
            # （驱动符冒号与分隔符是合法路径字符，必须保留）。
            # 0.2.17：白名单必须检查**最终本机路径**（candidate），而不是原始入参
            # path——file:// URI 的百分号编码（%20 等）不是元字符，还原出的本机
            # 路径才是真正交给 os.startfile 的东西。拿 path 判会把合法的
            # `file:///C:/Program%20Files/x` 因一个 % 误拒。
            suspicious = [c for c in candidate if c not in r"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789/_.- :\\"]
            if suspicious:
                raise BridgeError("INVALID_PARAMS", "Windows 路径含 shell 元字符，已拒绝")
            target = str(normalized)
        else:
            target = str(normalized.resolve())
        if system == "Darwin":
            return subprocess.call(["open", target]) == 0
        if system == "Windows":
            os.startfile(target)
            return True
        if system == "Linux":
            return subprocess.call(["xdg-open", target]) == 0
        return False

    def open_file_dialog(self, file_types=None, directory: str = "", multiple: bool = True,
                         with_status: bool = False):
        """Open a file dialog. Returns ``[{filename, ext, dir, path}, ...]`` by default.

        0.2.113: ``with_status=True`` returns ``{"files": [...], "cancelled":
        bool}`` instead — a native dialog cannot report "selected nothing", so
        an empty native result MEANS the user dismissed the dialog, and the
        dialog plugin (the grantable face) surfaces that while the historical
        ``system.openFileDialog`` alias keeps its plain-list shape byte-for-byte.
        """
        import webview
        window = self._require_window()
        # 0.2.10：directory 原样传入 webview.create_file_dialog。pywebview 在部分
        # 后端对不存在的目录静默回退到当前目录，但含 ".." 的 directory 在 Windows
        # 上可能跳到工作区外的任意位置——与 0.2.0 open_path 同型，加一道穿越守卫。
        if directory and ".." in Path(directory).parts:
            raise BridgeError("INVALID_PARAMS", "dialog 目录包含路径穿越（..），已拒绝")
        result = window.create_file_dialog(
            dialog_type=webview.OPEN_DIALOG, directory=directory,
            allow_multiple=multiple, file_types=_normalize_file_types(file_types),
        )
        if isinstance(result, (str, Path)):
            result = [result]
        files = [
            {"filename": Path(i).name, "ext": Path(i).suffix, "dir": str(Path(i).parent), "path": str(i)}
            for i in (result or [])
        ]
        if with_status:
            return {"files": files, "cancelled": not bool(result)}
        return files

    def save_file_dialog(self, filename: str = "", file_types=None, directory: str = "") -> str:
        import webview
        # 0.2.10：directory 穿越守卫（同 openFileDialog）。
        if directory and ".." in Path(directory).parts:
            raise BridgeError("INVALID_PARAMS", "dialog 目录包含路径穿越（..），已拒绝")
        result = self._require_window().create_file_dialog(
            dialog_type=webview.SAVE_DIALOG, directory=directory,
            save_filename=filename, file_types=_normalize_file_types(file_types),
        )
        return str(result[0]) if isinstance(result, (tuple, list)) and result else str(result or "")

    def select_directory(self, directory: str = "") -> str:
        import webview
        # 0.2.10：directory 穿越守卫（同 openFileDialog）。
        if directory and ".." in Path(directory).parts:
            raise BridgeError("INVALID_PARAMS", "dialog 目录包含路径穿越（..），已拒绝")
        result = self._require_window().create_file_dialog(dialog_type=webview.FOLDER_DIALOG, directory=directory)
        return str(result[0]) if isinstance(result, (tuple, list)) and result else str(result or "")

    def get_window_state(self, window: str = "") -> dict[str, Any]:
        target = self._resolve_window(window)
        return {"x": int(target.x), "y": int(target.y), "width": int(target.width),
                "height": int(target.height), "onTop": bool(target.on_top),
                # 0.2.106: fullscreen + hosting-monitor index (additive keys;
                # monitor is None when screens are unavailable — the state
                # read itself never fails for want of a screen list).
                "fullscreen": bool(getattr(target, "fullscreen", False)),
                # 0.2.107: maximized — the read-face dual of the persisted
                # maximized flag window_state.restore has honoured since
                # 0.2.42 (it stored it on save but never exposed it live).
                "maximized": bool(getattr(target, "maximized", False)),
                # 0.2.108: focused — the readable dual of the persisted
                # maximized flag (same conservative getattr-false fallback).
                "focused": bool(getattr(target, "focused", False)),
                "monitor": self._hosting_monitor_index(target)}

    @staticmethod
    def _hosting_index(screens: list[Any], cx: int, cy: int) -> int:
        """Index of the screen hosting point (cx, cy) (0.2.97/0.2.106).

        The containing screen wins; a point on no screen takes the NEAREST
        by center distance (same rule getMonitor has always used).
        """
        best_i, best_d = 0, None
        for i, screen in enumerate(screens):
            sx = int(getattr(screen, "x", 0))
            sy = int(getattr(screen, "y", 0))
            sw, sh = int(screen.width), int(screen.height)
            if sx <= cx < sx + sw and sy <= cy < sy + sh:
                return i
            dx = max(sx - cx, 0, cx - (sx + sw - 1))
            dy = max(sy - cy, 0, cy - (sy + sh - 1))
            dist = dx * dx + dy * dy
            if best_d is None or dist < best_d:
                best_i, best_d = i, dist
        return best_i

    def _hosting_monitor_index(self, target: Any) -> int | None:
        """The hosting screen's index for *target*, or None (0.2.106)."""
        try:
            screens = self._screens()
        except Exception:
            return None
        cx = int(target.x) + int(target.width) // 2
        cy = int(target.y) + int(target.height) // 2
        return self._hosting_index(screens, cx, cy)

    def _screens(self) -> list[Any]:
        """The platform's screen list, or MONITOR_UNAVAILABLE (0.2.97/0.2.98)."""
        try:
            import webview
        except Exception as exc:
            raise BridgeError(
                "MONITOR_UNAVAILABLE", f"无法读取显示器信息（pywebview 不可用）: {exc}"
            ) from exc
        screens = list(getattr(webview, "screens", None) or [])
        if not screens:
            raise BridgeError("MONITOR_UNAVAILABLE", "当前环境没有可用显示器")
        return screens

    @staticmethod
    def _describe_screen(screen: Any) -> dict[str, Any]:
        """One screen as the wire shape (shared by getMonitor/getAllMonitors)."""
        return {
            "x": int(getattr(screen, "x", 0)),
            "y": int(getattr(screen, "y", 0)),
            "width": int(screen.width),
            "height": int(screen.height),
            "scaleFactor": float(getattr(screen, "scale", 1.0) or 1.0),
        }

    def get_all_monitors(self) -> list[dict[str, Any]]:
        """Every available monitor, in platform order (0.2.98).

        The list twin of :meth:`get_window_monitor`: same shape per entry,
        whole list instead of the hosting one. Empty/unavailable raises
        ``MONITOR_UNAVAILABLE`` exactly like the single-screen read.
        """
        return [self._describe_screen(screen) for screen in self._screens()]

    def set_window_monitor(self, monitor: Any = None, window: str = "") -> dict[str, Any]:
        """Move *window* to CENTER it on monitor *monitor* (0.2.99).

        ``monitor`` is an index into :meth:`get_all_monitors`' list. The
        window keeps its size; its center lands on the target screen's
        center (never negative-offset — an oversized window aligns to the
        screen origin). An out-of-range or non-int index is
        ``INVALID_PARAMS`` naming the field and the count.
        """
        target = self._resolve_window(window)
        screens = self._screens()
        if isinstance(monitor, bool) or not isinstance(monitor, int):
            raise BridgeError(
                "INVALID_PARAMS",
                f"monitor 必须是整数索引（0..{len(screens) - 1}），得到 {monitor!r}")
        if not (0 <= monitor < len(screens)):
            raise BridgeError(
                "INVALID_PARAMS",
                f"monitor 索引越界：{monitor}（共 {len(screens)} 台显示器）",
            )
        info = self._describe_screen(screens[monitor])
        new_x = info["x"] + max(0, (info["width"] - int(target.width)) // 2)
        new_y = info["y"] + max(0, (info["height"] - int(target.height)) // 2)
        target.move(new_x, new_y)
        return {"persisted": self._persist_geometry(target, window)}

    def get_window_monitor(self, window: str = "") -> dict[str, Any]:
        """The monitor hosting *window* (0.2.97): dims, origin, scale factor.

        The containing screen is the one holding the window's CENTER; a
        window straddling two monitors reports the one its center sits on,
        and a fully off-screen window reports the NEAREST screen by center
        distance (never a guess). No screens (or no pywebview) is
        ``MONITOR_UNAVAILABLE`` — an environment fact, distinct from a bad
        label (``INVALID_PARAMS`` via ``_resolve_window``).
        """
        target = self._resolve_window(window)
        screens = self._screens()
        cx = int(target.x) + int(target.width) // 2
        cy = int(target.y) + int(target.height) // 2
        return self._describe_screen(screens[self._hosting_index(screens, cx, cy)])

    def minimize_window(self, window: str = "") -> bool:
        self._resolve_window(window).minimize(); return True

    def maximize_window(self, window: str = "") -> bool:
        self._resolve_window(window).maximize(); return True

    def restore_window(self, window: str = "") -> bool:
        self._resolve_window(window).restore(); return True

    def toggle_fullscreen(self, window: str = "") -> bool:
        self._resolve_window(window).toggle_fullscreen(); return True

    def close_window(self, window: str = "") -> bool:
        self._resolve_window(window).destroy(); return True

    # 0.2.91: geometry writers (the read side is get_window_state above).
    # Bounds mirror window_state's restore guard rails so a size written here
    # is a size restore() will accept tomorrow.
    def set_window_size(self, width: Any = None, height: Any = None, window: str = "") -> dict[str, Any]:
        from ..window_state import _WINDOW_MAX_SIDE, _WINDOW_MIN_SIDE

        target = self._resolve_window(window)
        w = _geometry_dimension(width, "width", _WINDOW_MIN_SIDE, _WINDOW_MAX_SIDE)
        h = _geometry_dimension(height, "height", _WINDOW_MIN_SIDE, _WINDOW_MAX_SIDE)
        target.resize(w, h)
        # 0.2.100: fit inside the hosting screen (same clamp restore() uses).
        # The hosting screen is read AFTER the resize (center may have moved);
        # when screens are unavailable the requested size stands unclamped.
        clamped = False
        try:
            from ..window_state import clamp_size

            monitor = self.get_window_monitor(window)
            cw, ch = clamp_size(w, h, monitor["width"], monitor["height"])
            if (cw, ch) != (w, h):
                w, h = cw, ch
                clamped = True
                target.resize(w, h)
        except Exception:
            pass    # no screens / broken geometry: the requested size stands
        # 0.2.92: write-through — a crash before close no longer loses this size.
        return {"persisted": self._persist_geometry(target, window),
                "clamped": clamped, "width": w, "height": h}

    def set_window_position(self, x: Any = None, y: Any = None, window: str = "") -> dict[str, Any]:
        target = self._resolve_window(window)
        px = _geometry_position(x, "x")
        py = _geometry_position(y, "y")
        target.move(px, py)
        return {"persisted": self._persist_geometry(target, window)}

    def set_window_fullscreen(self, fullscreen: Any = None, window: str = "") -> bool:
        """Explicitly enter/leave fullscreen (0.2.94) — the idempotent twin of toggle.

        ``fullscreen`` must be a bool. When the window is already in the
        wanted state this is a NO-OP (no toggle call): set-true twice stays
        fullscreen, which is exactly what ``toggle_fullscreen`` cannot
        promise. Pywebview exposes only the toggle verb, so the state change
        itself is one guarded toggle.
        """
        target = self._resolve_window(window)
        if not isinstance(fullscreen, bool):
            raise BridgeError(
                "INVALID_PARAMS", f"fullscreen 必须是布尔值，得到 {fullscreen!r}")
        if bool(getattr(target, "fullscreen", False)) == fullscreen:
            return True
        target.toggle_fullscreen()
        return True

    def _require_window(self) -> Any:
        window = self._window()
        if window is None:
            raise BridgeError("WINDOW_NOT_READY", "窗口尚未创建")
        return window

    def _resolve_window(self, label: str = "") -> Any:
        """Resolve a window by label, defaulting to the primary (0.2.50, G04 deepening).

        * an empty label -> the primary window, which is the historical
          single-window behaviour every existing caller relies on;
        * a label that names no window -> ``INVALID_PARAMS`` (an unresolvable
          target is a caller error, not a silent no-op: the 0.2.35 lesson —
          a dropped parameter is worse than a loud failure);
        * when the window registry is absent, only the primary exists and any
          non-empty label is refused.
        """
        if not label:
            return self._require_window()
        registry = getattr(self, "_window_registry", None)
        target = registry.resolve(label) if registry is not None else None
        if target is None:
            raise BridgeError(
                "INVALID_PARAMS",
                f"未知的窗口 label: {label!r}；可用窗口：{list(registry.labels()) if registry is not None else []}",
            )
        return target

    def set_window_registry(self, registry: Any) -> None:
        """Install the multi-window registry so window methods can address by label."""
        self._window_registry = registry

    def set_geometry_persister(self, provider: Any) -> None:
        """Install the per-label window-state provider (label -> manager) (0.2.92).

        When installed, ``window.setSize`` / ``window.setPosition`` persist
        the new geometry immediately (write-through) and report it as
        ``{"persisted": bool}``; without it they report ``persisted: False``
        (the resize/move itself always happens).
        """
        self._geometry_persister = provider

    def set_plugins_provider(self, provider: Any) -> None:
        """Install the plugin-names provider for ``get_app_info`` (0.2.93).

        ``provider()`` returns the registered third-party plugin namespaces;
        absent, ``get_app_info`` reports ``plugins: []``.
        """
        self._plugins_provider = provider

    def _persist_geometry(self, target: Any, label: str) -> bool:
        """Best-effort write-through of *target*'s live geometry. Never raises."""
        if self._geometry_persister is None:
            return False
        try:
            manager = self._geometry_persister(label or "")
            return bool(manager.save_now(target))
        except Exception:
            return False
