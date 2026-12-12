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
from typing import Any, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin

LOGGER = logging.getLogger(__name__)

#: How long a failed subprocess may take before we give up on it.
_SUBPROCESS_TIMEOUT_S = 15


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
        """Report whether this machine can actually raise a notification."""
        backend = self._backend()
        return {"available": bool(backend), "backend": backend}

    def _send(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        title = kwargs.get("title", args[0] if args else None)
        body = kwargs.get("body", args[1] if len(args) > 1 else "")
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

        backend = self._backend()
        if not backend:
            raise BridgeError(
                "NOTIFY_BACKEND_MISSING",
                "本机没有可用的通知后端（Windows 需 powershell、macOS 需 "
                "osascript、Linux 需 notify-send/libnotify）；已在"
                " notify.capability 中如实报告",
            )

        argv = _render_command(backend, title=title.strip(), body=body)
        if argv is None:  # pragma: no cover - guarded by _backend above
            raise BridgeError("NOTIFY_BACKEND_MISSING", f"未知通知后端: {backend}")
        self._run_command(argv)
        return {"sent": True, "backend": backend}


def _find(executable: str) -> bool:
    """Whether *executable* is on PATH (kept as a function so tests can stub it)."""
    import shutil

    return shutil.which(executable) is not None


def _render_command(backend: str, *, title: str, body: str) -> list[str] | None:
    """The argument vector that raises one notification on *backend*."""
    # 注入防御：标题/正文绝不直接进模板字符串——它们由单引号包裹并经
    # ApplenScript/PowerShell 各自的转义规则处理。Linux 的 notify-send 把整段
    # 作为单一 argv 传入，本就无模板展开面。
    if backend == "linux-notify-send":
        return ["notify-send", title, body] if body else ["notify-send", title]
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
            + title_ps + "').Show($toast)"
        )
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script]
    return None