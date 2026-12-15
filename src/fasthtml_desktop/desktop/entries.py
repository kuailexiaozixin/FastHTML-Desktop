# [vendored from kuailexiaozixin/wesktop (MIT)] Adapted: bundle id namespace wesktop -> fasthtml_desktop.
# Source: https://github.com/kuailexiaozixin/wesktop

"""Cross-platform desktop entry creation and removal for Linux .desktop files, macOS .app bundles, and Windows Start Menu shortcuts."""

from __future__ import annotations

import importlib.util
import logging
import platform
import shutil
import stat
import subprocess
import textwrap
from collections.abc import Sequence
from pathlib import Path, PureWindowsPath

log = logging.getLogger(__name__)


def _validate_entry_name(name: Any) -> str:
    """Validate a desktop-entry / launcher ``name`` and return it as ``str``.

    0.2.2 introduced this check for ``create_entry``; 0.2.22 found the sibling
    entry APIs were still unguarded:

    - ``create_launcher`` / ``launcher_path`` built
      ``~/.local/bin/<name>-open``, so ``"../../evil"`` escaped the bin dir and
      ``create_launcher`` then **wrote an executable (chmod +x) at an arbitrary
      path**;
    - ``remove_entry`` / ``remove_launcher`` / ``entry_exists`` derived delete
      and existence paths from ``name``, so ``"../../victim"`` became an
      **arbitrary-file unlink**.

    Every function taking a ``name`` now routes through here.

    0.2.38 also widened the character set: the original `[A-Za-z0-9 _.-]+
    allowlist` was ASCII-only, so a perfectly legal CJK app name (which
    ``Settings.project.name`` accepts) was rejected at the entry step — an
    inconsistency between two layers of the same framework. The rule is now a
    DENYLIST matching Settings' own (0.2.0) contract plus the XML special set
    that the macOS plist interpolation needs:

      rejected: empty, ``.``/``..``, control chars,
                and any of ``< > : " / \\ | ? * & '``
                (path separators, Windows-reserved filenames, XML specials)
      allowed: everything else printable, including non-ASCII (e.g. 我的应用)
    """
    text = str(name)
    if not text or text in (".", "..") or any(ord(c) < 32 for c in text) \
            or any(c in text for c in "<>:\"/\\|?*&'"):
        raise ValueError(f"桌面项名称非法（含路径穿越/控制字符/保留字符）: {name!r}")
    return text


def create_entry(
    name: str,
    command: str,
    *,
    icon: str | Path | None = None,
    comment: str = "",
    categories: str = "Utility;",
    identifier: str = "com.fasthtml_desktop",
) -> Path:
    """Create a platform-native desktop entry. Returns the path of the created entry.

    *command* is a full, already-quoted command line. On Linux/macOS, quote
    arguments with shlex.quote. On Windows, double-quote any path or argument
    containing spaces (see :func:`quote_windows_command`).

    *identifier* namespaces the macOS ``CFBundleIdentifier`` (0.2.0). Pass the
    app's reverse-domain identifier (e.g. ``com.example``) so two distinct apps
    with the same display name don't collide in LaunchServices.

    0.2.2: *name* is validated against path traversal / control chars before any
    filesystem write — it is spliced into the entry filename on every platform,
    so a value like ``../evil`` or ``a\\0b`` would escape the entry directory.
    """
    _validate_entry_name(name)
    # 0.2.38: 校验 identifier —— 它被直接插进 Info.plist 的 XML 文本
    # （<string>{bundle_id}</string>），不经任何转义。一个带 "&" 或 "<" 的
    # identifier 会生成**格式错误的 plist**（"&y;" 被当成 XML 实体解析），
    # macOS 随后读不出这个 bundle。0.2.0 只校验了 name，漏了这个参数。
    _identifier = str(identifier)
    if (not _identifier.strip() or any(ord(c) < 32 for c in _identifier)
            or _identifier != _identifier.strip()
            or any(c in _identifier for c in "&<>\"'/\\|")):
        raise ValueError(
            f"identifier 必须是非空、不含首尾空白且不含 XML 特殊字符"
            f"（& < > \\\" ' / \\\\ |）的字符串，得到 {identifier!r}"
        )
    system = platform.system()
    if system == "Linux":
        return _create_linux(name, command, icon=icon, comment=comment, categories=categories)
    elif system == "Darwin":
        return _create_macos(name, command, icon=icon, comment=comment, identifier=identifier)
    elif system == "Windows":
        return _create_windows(name, command, icon=icon, comment=comment)
    else:
        raise OSError(f"Unsupported platform: {system}")


def remove_entry(name: str) -> bool:
    """Remove a desktop entry (and its launcher script, if any).

    Returns True if something was removed.

    0.2.22: *name* is validated first — it is spliced into the entry/launcher
    filename, so an unvalidated value made this an **arbitrary-file unlink**.
    """
    _validate_entry_name(name)
    system = platform.system()
    if system == "Linux":
        removed = _remove_linux(name)
    elif system == "Darwin":
        removed = _remove_macos(name)
    elif system == "Windows":
        # Windows shortcuts point directly at their target -- no launcher script.
        return _remove_windows(name)
    else:
        return False
    # Also remove the companion launcher script so it doesn't leak in ~/.local/bin
    if remove_launcher(name):
        removed = True
    return removed


def entry_exists(name: str) -> bool:
    """Check whether a desktop entry already exists for *name* on this platform.

    0.2.22: *name* is validated first so a traversal value cannot probe for a
    file outside the entry directory.
    """
    _validate_entry_name(name)
    system = platform.system()
    if system == "Linux":
        return (_linux_apps_dir() / f"{name}.desktop").exists()
    elif system == "Darwin":
        return (_macos_apps_dir() / f"{name}.app").exists()
    elif system == "Windows":
        return (_windows_start_menu_dir() / f"{name}.lnk").exists()
    return False


# ---------------------------------------------------------------------------
# Launcher scripts (POSIX only)
# ---------------------------------------------------------------------------

def _launcher_dir() -> Path:
    return Path.home() / ".local" / "bin"


def launcher_name(name: str) -> str:
    """Derive the launcher script name for an app: slugged name + '-open'.

    0.2.22: *name* is validated first — an unvalidated value would let the
    derived path escape ``~/.local/bin`` (see :func:`_validate_entry_name`).
    """
    return _validate_entry_name(name).lower().replace(" ", "-") + "-open"


def launcher_path(name: str) -> Path:
    """Path of the launcher script for *name* (POSIX platforms)."""
    return _launcher_dir() / launcher_name(name)


def create_launcher(name: str, command: str) -> Path:
    """Create an executable launcher script for *name* that execs *command*.

    *command* must be a fully shell-quoted POSIX command line. Only supported
    on Linux and macOS -- a POSIX shell script cannot execute on Windows, so
    Windows shortcuts must point directly at their target instead.

    0.2.22: *name* is validated before any write — an unvalidated value could
    place this chmod +x script outside ``~/.local/bin``.

    0.2.36: refuse to clobber another app's launcher. ``launcher_name`` slugs
    the display name, so ``"My App"``, ``"My-App"`` and ``"my app"`` all map to
    the SAME ``my-app-open`` path — registering a second app under a
    space/hyphen/case variant silently overwrote the first one's start script,
    and ``remove_entry`` could then delete the wrong app's launcher. A
    re-registration with the IDENTICAL command is still allowed (idempotent
    refresh); a differing one is refused with an explicit error.
    """
    system = platform.system()
    if system not in ("Linux", "Darwin"):
        raise OSError(
            f"Launcher scripts are not supported on {system}. On Windows, "
            f"point the shortcut directly at the target command instead."
        )
    path = launcher_path(name)
    desired = f"#!/bin/sh\nexec {command}\n"
    if path.exists():
        try:
            existing = path.read_text(encoding="utf-8")
        except OSError:
            existing = None
        if existing is not None and existing != desired:
            raise ValueError(
                f"启动脚本 {path} 已存在且内容不同（应用显示名 {name!r} 与既有启动器"
                " slug 冲突？空格/连字符/大小写变体会归并到同一路径）；"
                "命令相同的重复创建是允许的，不同则请改名。"
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(desired, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def remove_launcher(name: str) -> bool:
    """Remove the launcher script for *name*. Returns True if it existed.

    0.2.22: *name* is validated first — an unvalidated value made this an
    arbitrary-file unlink outside ``~/.local/bin``.
    """
    path = launcher_path(name)   # validates via launcher_name()
    if path.exists():
        path.unlink()
        return True
    return False


# ---------------------------------------------------------------------------
# Linux
# ---------------------------------------------------------------------------

def _linux_apps_dir() -> Path:
    return Path.home() / ".local" / "share" / "applications"


def _linux_icons_dir() -> Path:
    return Path.home() / ".local" / "share" / "icons" / "hicolor" / "256x256" / "apps"


def _create_linux(
    name: str,
    command: str,
    *,
    icon: str | Path | None = None,
    comment: str = "",
    categories: str = "Utility;",
) -> Path:
    apps_dir = _linux_apps_dir()
    apps_dir.mkdir(parents=True, exist_ok=True)

    icon_value = ""
    if icon is not None:
        icon_path = Path(icon)
        if icon_path.is_file():
            icons_dir = _linux_icons_dir()
            icons_dir.mkdir(parents=True, exist_ok=True)
            dest = icons_dir / f"{name}.png"
            shutil.copy2(icon_path, dest)
            icon_value = str(dest)
        else:
            # Treat as a theme icon name
            icon_value = str(icon)

    # Per the Desktop Entry spec, literal percent signs in Exec must be
    # escaped as %% so they are not parsed as field codes (%U, %f, ...).
    exec_value = command.replace("%", "%%")

    # 0.2.24：.desktop 是逐行 key=value 格式。0.2.21 给 control 文件加过同样的
    # 单行校验，但这里 Name/Exec/Comment/Categories 四个插值里 comment、
    # categories 与 command 都**没有**校验——含 \n 的 comment 会注入一个伪造的
    # key 行（例如 "\nExec=/evil"），categories 含 \n 直接破坏分类解析。
    # 现在对四个字段统一做单行校验（name 已在 create_entry 入口由
    # _validate_entry_name 校验，这里再查一次换行/NUL）。
    for _field, _value in (("name", name), ("command", command),
                           ("comment", comment), ("categories", categories)):
        if any(c in _value for c in "\n\r\0"):
            raise ValueError(f"[desktop] {_field} 必须是单行文本（含换行，已拒绝）")

    desktop_path = apps_dir / f"{name}.desktop"
    desktop_path.write_text(
        textwrap.dedent(f"""\
            [Desktop Entry]
            Type=Application
            Name={name}
            Exec={exec_value}
            Icon={icon_value}
            Comment={comment}
            Categories={categories}
            Terminal=false
        """)
    )

    # Validate if tool is available
    if shutil.which("desktop-file-validate"):
        result = subprocess.run(
            ["desktop-file-validate", str(desktop_path)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            log.warning("desktop-file-validate: %s", result.stderr.strip() or result.stdout.strip())

    # Update database if tool is available
    if shutil.which("update-desktop-database"):
        subprocess.run(
            ["update-desktop-database", str(apps_dir)],
            capture_output=True,
        )

    return desktop_path


def _remove_linux(name: str) -> bool:
    removed = False
    desktop_path = _linux_apps_dir() / f"{name}.desktop"
    if desktop_path.exists():
        desktop_path.unlink()
        removed = True
    icon_path = _linux_icons_dir() / f"{name}.png"
    if icon_path.exists():
        icon_path.unlink()
        removed = True
    return removed


# ---------------------------------------------------------------------------
# macOS
# ---------------------------------------------------------------------------

def _macos_apps_dir() -> Path:
    return Path.home() / "Applications"


def _create_macos(
    name: str,
    command: str,
    *,
    icon: str | Path | None = None,
    comment: str = "",
    identifier: str = "com.fasthtml_desktop",
) -> Path:
    slug = name.lower().replace(" ", "-")
    bundle_id = f"{identifier}.{slug}"
    app_dir = _macos_apps_dir() / f"{name}.app"
    contents = app_dir / "Contents"
    macos_dir = contents / "MacOS"
    resources_dir = contents / "Resources"

    macos_dir.mkdir(parents=True, exist_ok=True)
    resources_dir.mkdir(parents=True, exist_ok=True)

    # Info.plist
    icon_filename = ""
    if icon is not None:
        icon_path = Path(icon)
        if icon_path.is_file():
            dest = resources_dir / "icon.icns"
            shutil.copy2(icon_path, dest)
            icon_filename = "icon"

    plist = textwrap.dedent(f"""\
        <?xml version="1.0" encoding="UTF-8"?>
        <!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
          "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
        <plist version="1.0">
        <dict>
            <key>CFBundleExecutable</key>
            <string>launcher</string>
            <key>CFBundleName</key>
            <string>{name}</string>
            <key>CFBundleDisplayName</key>
            <string>{name}</string>
            <key>CFBundleIdentifier</key>
            <string>{bundle_id}</string>
            <key>CFBundleVersion</key>
            <string>1.0</string>
            <key>CFBundlePackageType</key>
            <string>APPL</string>
            <key>CFBundleIconFile</key>
            <string>{icon_filename}</string>
            <key>NSHighResolutionCapable</key>
            <true/>
        </dict>
        </plist>
    """)
    (contents / "Info.plist").write_bytes(plist.encode("utf-8"))

    # Launcher script
    launcher = macos_dir / "launcher"
    launcher.write_text(f"#!/bin/bash\nexec {command}\n")
    launcher.chmod(0o755)

    return app_dir


def _remove_macos(name: str) -> bool:
    app_dir = _macos_apps_dir() / f"{name}.app"
    if app_dir.exists():
        shutil.rmtree(app_dir)
        return True
    return False


# ---------------------------------------------------------------------------
# Windows
# ---------------------------------------------------------------------------

def _windows_start_menu_dir() -> Path:
    import os

    appdata = os.environ.get("APPDATA", "")
    if not appdata:
        raise OSError("APPDATA environment variable not set")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def _split_windows_command(command: str) -> tuple[str, str]:
    """Split a Windows command line into (target, arguments).

    Quoting contract: a target path containing spaces MUST be double-quoted,
    e.g. ``'"C:\\Program Files\\app.exe" --arg'``. Unquoted commands split at
    the first whitespace. An unquoted absolute-path target whose first token
    has no file extension is almost certainly a spaces-in-path target
    truncated at the first space -- that is a hard error instead of silently
    producing a shortcut to a nonexistent target.
    """
    command = command.strip()
    if not command:
        raise ValueError("Empty Windows shortcut command")
    if command.startswith('"'):
        end = command.find('"', 1)
        if end == -1:
            raise ValueError(f"Unterminated quote in Windows command: {command!r}")
        target = command[1:end]
        arguments = command[end + 1:].strip()
        return target, arguments
    parts = command.split(None, 1)
    target = parts[0]
    arguments = parts[1] if len(parts) > 1 else ""
    is_abs_path = len(target) >= 3 and target[0].isalpha() and target[1] == ":" and target[2] in "\\/"
    if arguments and is_abs_path and "." not in PureWindowsPath(target).name:
        raise ValueError(
            f"Ambiguous Windows command {command!r}: the target looks like an "
            f"absolute path truncated at a space. Double-quote targets that "
            f"contain spaces, e.g. '\"C:\\Program Files\\app.exe\" --arg'."
        )
    return target, arguments


def quote_windows_command(parts: Sequence[str]) -> str:
    """Join command parts into a Windows command line.

    Follows the quoting contract of :func:`_split_windows_command`: any part
    containing whitespace is double-quoted.
    """
    quoted = []
    for part in parts:
        if '"' in part:
            raise ValueError(
                f"Embedded double quote is not supported in a Windows "
                f"command part: {part!r}"
            )
        quoted.append(f'"{part}"' if (" " in part or "\t" in part) else part)
    return " ".join(quoted)


def _windows_com_available() -> bool:
    """Whether the pywin32 COM backend is importable."""
    return importlib.util.find_spec("win32com") is not None


def _create_windows(
    name: str,
    command: str,
    *,
    icon: str | Path | None = None,
    comment: str = "",
) -> Path:
    start_menu = _windows_start_menu_dir()
    start_menu.mkdir(parents=True, exist_ok=True)
    lnk_path = start_menu / f"{name}.lnk"

    target, arguments = _split_windows_command(command)
    icon_location = str(icon) if icon else ""

    # Explicit backend selection: choose by pywin32 availability up front.
    # Once chosen, a failure is a hard error with the real exception --
    # never silently retried via the other backend.
    if _windows_com_available():
        return _create_windows_com(lnk_path, target, arguments, icon_location, comment)
    return _create_windows_powershell(lnk_path, target, arguments, icon_location, comment)


def _create_windows_com(
    lnk_path: Path,
    target: str,
    arguments: str,
    icon_location: str,
    comment: str,
) -> Path:
    import win32com.client  # type: ignore[import-untyped]

    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(str(lnk_path))
    shortcut.TargetPath = target
    shortcut.Arguments = arguments
    shortcut.Description = comment
    if icon_location:
        shortcut.IconLocation = icon_location
    shortcut.save()
    return lnk_path


def _create_windows_powershell(
    lnk_path: Path,
    target: str,
    arguments: str,
    icon_location: str,
    comment: str,
) -> Path:
    # Escape single quotes for PowerShell strings
    def ps_escape(s: str) -> str:
        return s.replace("'", "''")

    script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{ps_escape(str(lnk_path))}'); "
        f"$s.TargetPath = '{ps_escape(target)}'; "
        f"$s.Arguments = '{ps_escape(arguments)}'; "
        f"$s.Description = '{ps_escape(comment)}'; "
    )
    if icon_location:
        script += f"$s.IconLocation = '{ps_escape(icon_location)}'; "
    script += "$s.Save()"

    subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        check=True,
        capture_output=True,
    )
    return lnk_path


def _remove_windows(name: str) -> bool:
    lnk_path = _windows_start_menu_dir() / f"{name}.lnk"
    if lnk_path.exists():
        lnk_path.unlink()
        return True
    return False
