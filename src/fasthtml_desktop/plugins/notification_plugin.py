"""Third official plugin: desktop notifications (``notify`` namespace).

Tauri's ``notification`` plugin is the third-high-frequency official capability
after sql/clipboard: an app needs to raise a native OS notification when work
finishes in the background.

This plugin is stdlib-only, and it is **honest about the platform**:

* Windows  — a real toast via a PowerShell ``ToastNotification`` call (no extra
  dependency, and the shell already ships);
* Linux    — ``notify-send`` when ``libnotify`` is installed (the standard
  freedesktop path);
* macOS    — ``osascript -e 'display notification ...'`` (AppleScript, the
  no-dependency route);
* anything else, or a missing toolchain — a diagnosable ``NOTIFY_BACKEND_MISSING``
  **instead of a silent no-op** (a notification the user never sees is the
  worst outcome: the app believes it told them something).

``subprocess`` errors are logged and folded into that diagnostic, so a broken
toast never raises into the GUI event loop.
"""
from __future__ import annotations

import logging
import subprocess
import sys
from typing import Any, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin

LOGGER = logging.getLogger(__name__)

#: How long a failed subprocess may take before we give up on it.
_SUBPROCESS_TIMEOUT_S = 15

#: Fallback AppUserModelID when the app object does not expose settings.
#: The AUMID is an application identity, never the notification title.
_FROZEN_AUMID_FALLBACK = "fasthtml_desktop.app"


def _is_frozen() -> bool:
    """Whether this process is a PyInstaller/py2app-style frozen build.

    ``sys.frozen`` is set by both PyInstaller (≥3) and py2app; ``_MEIPASS``
    is PyInstaller's marker. Onefile and onedir share the runtime constraint.
    """
    return bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS")


def _probe_windows_toast() -> bool:
    """Whether the WinRT toast runtime type is reachable (no toast is shown).

    Any failure (timeout, missing powershell, non-zero exit) is ``False`` —
    a probe must answer, never raise. It cannot prove an AppUserModelID is
    registered, so the frozen path still treats a non-zero send as failure.
    """
    script = (
        "try { "
        "[Windows.UI.Notifications.ToastNotificationManager, "
        "Windows.UI.Notifications, ContentType = WindowsRuntime] | "
        "Out-Null; 'TOAST_OK' } catch { 'TOAST_NO' }"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, timeout=_SUBPROCESS_TIMEOUT_S, check=False)
    except Exception:
        return False
    return result.returncode == 0 and b"TOAST_OK" in (result.stdout or b"")


class NotificationPlugin(Plugin):
    """Desktop notifications, across the three supported platforms."""

    name = "notify"

    # --- Plugin protocol -------------------------------------------------------------

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        return {
            "send": self._send,
            "capability": self._capability,
        }

    # --- plumbing ------------------------------------------------------------------------

    def _backend(self) -> str:
        """The platform backend name; raises a diagnosable error when unavailable.

        The capability probe and the send path share this so they can never
        disagree — a plugin that reports "will work" and then fails is a bug.
        """
        import platform

        system = platform.system()
        if system == "Windows":
            return "windows-toast" if _find("powershell.exe") else ""
        if system == "Darwin":
            return "macos-applescript" if _find("osascript") else ""
        if system == "Linux":
            return "linux-notify-send" if _find("notify-send") else ""
        return ""

    def _run_command(self, argv: list[str]) -> str:
        """Run *argv*, folding every failure into NOTIFY_BACKEND_MISSING."""
        try:
            result = subprocess.run(
                argv, capture_output=True, timeout=_SUBPROCESS_TIMEOUT_S, check=False)
        except Exception as exc:
            # A timeout or an OS-level spawn failure: the notification did not
            # happen, and the caller must be told so, not misled.
            raise BridgeError(
                "NOTIFY_FAILED", f"通知命令执行失败: {exc}"
            ) from exc
        if result.returncode != 0:
            stderr = (result.stderr or b"").decode("utf-8", "replace").strip()
            raise BridgeError(
                "NOTIFY_FAILED", f"通知命令返回非零（{result.returncode}）: {stderr}"
            )
        return (result.stdout or b"").decode("utf-8", "replace").strip()

    # --- commands ---------------------------------------------------------------------------

    def _capability(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        """Report whether this machine can actually raise a notification.

        0.2.114: ``actions`` reports whether the backend can also RETURN a
        button click (only ``linux-notify-send`` can — ``--wait`` prints the
        chosen action id). The Windows toast and the macOS AppleScript routes
        are fire-and-forget mechanisms with no click channel; reporting
        ``actions: False`` there is the same honesty this plugin applies to
        the backend itself.

        0.2.117: ``icon`` reports whether the backend accepts an icon
        (a theme name or image path) — again only ``linux-notify-send``.
        """
        backend = self._backend()
        return {"available": bool(backend), "backend": backend,
                "actions": backend == "linux-notify-send",
                "icon": backend == "linux-notify-send"}

    def _send(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        title = kwargs.get("title", args[0] if args else None)
        body = kwargs.get("body", args[1] if len(args) > 1 else "")
        actions = kwargs.get("actions")          # 0.2.114
        icon = kwargs.get("icon")                # 0.2.117
        # 0.2.59: an explicit message beats the bridge's generic one.
        if not isinstance(title, str) or not title.strip():
            raise BridgeError(
                "INVALID_PARAMS", f"notify.send 的 title 必须是非空字符串，得到 {title!r}"
            )
        if body is None:
            body = ""
        if not isinstance(body, str):
            raise BridgeError(
                "INVALID_PARAMS", f"notify.send 的 body 必须是字符串，得到 {type(body).__name__}"
            )
        parsed_actions = _validate_actions(actions)
        parsed_icon = _validate_icon(icon)

        backend = self._backend()
        if not backend:
            raise BridgeError(
                "NOTIFY_BACKEND_MISSING",
                "本机没有可用的通知后端（Windows 需 powershell、macOS 需 "
                "osascript、Linux 需 notify-send/libnotify）；已在"
                " notify.capability 中如实报告",
            )
        # 0.2.114: only the Linux route can report a click. Asking the others
        # for buttons would silently drop them — the exact failure this
        # plugin exists to avoid — so refuse diagnosably instead.
        if parsed_actions and backend != "linux-notify-send":
            raise BridgeError(
                "NOTIFY_ACTIONS_UNSUPPORTED",
                f"当前后端（{backend}）无法回报通知按钮点击；"
                "动作按钮仅 Linux notify-send 支持（见 notify.capability 的 actions 字段）",
            )
        # 0.2.117: same honesty for the icon. notify-send accepts -i (theme
        # name or image path); the Windows ToastText02 route and macOS
        # AppleScript have no icon surface in this plugin's mechanism, and
        # silently dropping a requested icon would be the same lie.
        if parsed_icon and backend != "linux-notify-send":
            raise BridgeError(
                "NOTIFY_ICON_UNSUPPORTED",
                f"当前后端（{backend}）不支持通知图标；"
                "图标仅 Linux notify-send 支持（见 notify.capability 的 icon 字段）",
            )

        argv = None
        if backend == "windows-toast" and _is_frozen():
            # 0.2.136: A packaged Windows app can reach PowerShell yet register
            # nothing: WinRT refuses without a valid AppUserModelID / Start
            # Menu shortcut, while the subprocess failure previously read as
            # ``NOTIFY_FAILED`` and a successful PowerShell exit could still
            # raise nothing visible. "Sent" is reported only after the send
            # actually succeeded — a frozen failure names the fix, not silence.
            if not _probe_windows_toast():
                raise BridgeError(
                    "NOTIFY_WINDOWS_FROZEN_UNVERIFIED",
                    "冻结应用中的 Windows 通知先验失败：WinRT 通知运行时不可达；"
                    "打包产物需要 appUserModelID/开始菜单快捷方式（见 notify.capability "
                    "的 Windows 后端）。",
                )
            argv = _render_command(
                backend, title=title.strip(), body=body,
                actions=parsed_actions, icon=parsed_icon, aumid=self._aumid())
            try:
                self._run_command(argv)
            except BridgeError as exc:
                raise BridgeError(
                    "NOTIFY_FAILED",
                    "冻结应用中的 Windows 通知发送失败：请检查 appUserModelID/"
                    "开始菜单快捷方式是否存在且与目标 EXE 匹配。"
                    f"（底层原因：{exc}）",
                ) from exc
            return {"sent": True, "backend": backend, "action": None}

        argv = _render_command(
            backend, title=title.strip(), body=body,
            actions=parsed_actions, icon=parsed_icon, aumid=self._aumid())
        if argv is None:  # pragma: no cover - guarded by _backend above
            raise BridgeError("NOTIFY_BACKEND_MISSING", f"未知通知后端: {backend}")
        stdout = self._run_command(argv)
        chosen = None
        if parsed_actions:
            token = stdout.strip()
            if token in {a["id"] for a in parsed_actions}:
                chosen = token
        return {"sent": True, "backend": backend, "action": chosen}

    def _probe_windows_toast(self) -> bool:
        """Instance facade for :func:`_probe_windows_toast` (test seam)."""
        return _probe_windows_toast()

    def _aumid(self) -> str:
        """The app's AppUserModelID for Windows toasts (0.2.136).

        The previous script passed the notification title into
        ``CreateToastNotifier`` — that is not an app identity, so a frozen
        build could "register" a fresh notifier for a per-message string and
        still show nothing. Prefer ``settings.app_id``, then the mounted app
        object's own name, then a stable fallback.
        """
        app = self._app
        settings = getattr(app, "settings", None)
        identity = str(getattr(settings, "app_id", "") or getattr(app, "name", "")
                       or "").strip()
        return identity or _FROZEN_AUMID_FALLBACK


def _find(executable: str) -> bool:
    """Whether *executable* is on PATH (kept as a function so tests can stub it)."""
    import shutil

    return shutil.which(executable) is not None


def _validate_icon(raw: Any) -> str:
    """Validate the optional ``icon`` (0.2.117): a non-empty theme name or path.

    ``None`` means absent. Empty strings and non-strings are caller bugs and
    fail ``INVALID_PARAMS`` naming the field — before any backend runs.
    """
    if raw is None:
        return ""
    if not isinstance(raw, str) or not raw.strip():
        raise BridgeError(
            "INVALID_PARAMS",
            f"notify.send 的 icon 必须是非空字符串（主题名或图片路径），得到 {raw!r}",
        )
    return raw


def _validate_actions(raw: Any) -> list[dict[str, str]]:
    """Validate the optional ``actions`` list (0.2.114): 0..3 {id, title} entries.

    ``None`` (and an empty list) mean "no actions". Anything else malformed is
    ``INVALID_PARAMS`` naming the field — a public API boundary, so this
    fails BEFORE any backend is touched. Ids may not contain ``=`` or
    whitespace: the Linux mechanism joins id and label with ``=``.
    """
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise BridgeError(
            "INVALID_PARAMS",
            f"notify.send 的 actions 必须是数组，得到 {type(raw).__name__}",
        )
    if len(raw) > 3:
        raise BridgeError(
            "INVALID_PARAMS",
            f"notify.send 的 actions 最多 3 个（桌面通知的按钮上限），得到 {len(raw)} 个",
        )
    parsed: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, entry in enumerate(raw):
        if not isinstance(entry, Mapping):
            raise BridgeError(
                "INVALID_PARAMS",
                f"notify.send 的 actions[{index}] 必须是对象 {{id, title}}，得到 {entry!r}",
            )
        action_id = entry.get("id")
        title = entry.get("title")
        if not isinstance(action_id, str) or not action_id.strip():
            raise BridgeError(
                "INVALID_PARAMS",
                f"notify.send 的 actions[{index}].id 必须是非空字符串，得到 {action_id!r}",
            )
        if "=" in action_id or any(ch.isspace() for ch in action_id):
            raise BridgeError(
                "INVALID_PARAMS",
                f"notify.send 的 actions[{index}].id 不能含 '=' 或空白，得到 {action_id!r}",
            )
        if not isinstance(title, str) or not title.strip():
            raise BridgeError(
                "INVALID_PARAMS",
                f"notify.send 的 actions[{index}].title 必须是非空字符串，得到 {title!r}",
            )
        if action_id in seen:
            raise BridgeError(
                "INVALID_PARAMS",
                f"notify.send 的 actions 存在重复 id: {action_id!r}",
            )
        seen.add(action_id)
        parsed.append({"id": action_id, "title": title})
    return parsed


def _render_command(backend: str, *, title: str, body: str,
                    actions: list[dict[str, str]] | None = None,
                    icon: str = "", aumid: str = "") -> list[str] | None:
    """The argument vector that raises one notification on *backend*.

    0.2.114: with *actions* (Linux only — the only route that can report a
    click), notify-send gains ``--wait`` plus one ``-A id=label`` per action;
    the chosen id comes back on stdout. The other backends never reach this
    with actions (send refuses first), so their branches ignore the parameter.

    0.2.117: with *icon* (Linux only), notify-send gains ``-i <icon>`` — a
    freedesktop icon THEME name or an image file path, passed as one argv
    element (no shell-template surface). Other backends refuse earlier.

    0.2.136: *aumid* (Windows only) is the application identity handed to
    ``CreateToastNotifier``. It defaults to the framework identity and is
    never the notification title.
    """
    # 注入防御：标题/正文绝不直接进模板字符串——它们由单引号包裹并经
    # ApplenScript/PowerShell 各自的转义规则处理。Linux 的 notify-send 把整段
    # 作为单一 argv 传入，本就无模板展开面。
    if backend == "linux-notify-send":
        argv = ["notify-send"]
        if actions:
            argv.append("--wait")
            for action in actions:
                argv += ["-A", f"{action['id']}={action['title']}"]
        if icon:
            argv += ["-i", icon]
        argv.append(title)
        if body:
            argv.append(body)
        return argv
    if backend == "macos-applescript":
        # 'display notification "body" with title "title"' — double quotes are the
        # shell-escape boundary inside the AppleScript string literal.
        script = (
            'display notification "' + body.replace('\\', '\\\\').replace('"', '\\"')
            + '" with title "' + title.replace('\\', '\\\\').replace('"', '\\"') + '"'
        )
        return ["osascript", "-e", script]
    if backend == "windows-toast":
        # A minimal toast that does not need a WinRT module load: the ToastText02
        # template registered by the system's AppUserModelId.
        title_ps = title.replace("'", "''")
        body_ps = body.replace("'", "''")
        aumid_ps = (aumid or _FROZEN_AUMID_FALLBACK).replace("'", "''")
        script = (
            "$template = [Windows.UI.Notifications.ToastNotificationManager, "
            "Windows.UI.Notifications, ContentType = WindowsRuntime]::"
            "GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::"
            "ToastText02);"
            "$text = $template.GetElementsByTagName('text');"
            "$text.Item(0).AppendChild($template.CreateTextNode('" + title_ps + "')) > $null;"
            "$text.Item(1).AppendChild($template.CreateTextNode('" + body_ps + "')) > $null;"
            "$toast = [Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, "
            "ContentType = WindowsRuntime]::new($template);"
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
            "ContentType = WindowsRuntime]::CreateToastNotifier('"
            + aumid_ps + "').Show($toast)"
        )
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]
    return None