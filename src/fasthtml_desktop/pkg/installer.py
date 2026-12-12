# [vendored from kuailexiaozixin/PPX (AGPL-3.0)] Source: https://github.com/kuailexiaozixin/PPX
"""Create and verify the native installer for the current platform.

Verbatim from PPX packaging/installer.py; only names/paths changed.
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from ..settings import Settings


class PackagingError(RuntimeError):
    pass


def _linux_format(settings: Settings) -> str:
    """The Linux installer format: ``deb`` (default), ``appimage``, or ``rpm``.

    0.2.55 added AppImage; 0.2.56 adds rpm (Fedora/RHEL's native package
    manager, which Tauri's Linux target also supports). Configured by
    ``[packaging] linuxFormat``; an absent/unknown value falls back to ``deb``
    so every existing app is byte-for-byte unchanged.
    """
    configured = str(getattr(getattr(settings, "packaging", None), "linux_format", "") or "").strip().lower()
    return configured if configured in ("appimage", "rpm") else "deb"


# The desktop entry / AppRun inside an AppImage. `AppRun` is the executable the
# squashed-filesystem runtime's bootstrapper invokes, and it MUST be executable
# and relative to AppDir root — Tauri emits the same shape.
_APPRUN = "#!/bin/sh\n# 0.2.55: AppImage bootstrapper entry (Tauri parity)\nHERE=\"$(dirname \"$(readlink -f \"${0}\")\")\"\nexec \"$HERE/usr/bin/@SLUG@\" \"$@\"\n"

# The desktop entry installed inside the AppDir; the SAME field set
# `_linux` writes into the deb's /usr/share/applications (0.2.2's newline
# discipline applies: single-line values only).
_DESKTOP_ENTRY = (
    "[Desktop Entry]\n"
    "Name=@NAME@\n"
    "Comment=@COMMENT@\n"
    "Exec=@SLUG@\n"
    "Icon=@SLUG@\n"
    "Terminal=false\n"
    "Type=Application\n"
    "Categories=Utility;\n"
)


def installer_path(root: Path, settings: Settings, system: Optional[str] = None) -> Path:
    current = system or platform.system()
    # 0.2.66: the suffix now comes from the format-plugin registry
    # (packaging_plugin.py), with the same fallback the pre-0.2.66 dict used.
    from .packaging_plugin import output_suffix_for

    if current == "Linux":
        suffix = output_suffix_for("Linux", _linux_format(settings)) or "Linux.deb"
    else:
        suffix = {
            "Darwin": output_suffix_for("Darwin", "macos"),
            "Windows": output_suffix_for("Windows", "windows"),
        }.get(current) or {"Darwin": "macOS.dmg", "Windows": "Windows.exe"}.get(current)
    if suffix is None:
        raise PackagingError(f"不支持的平台: {current}")
    # 0.2.7：name/version 是写进文件名的。Windows 拒绝 : " < > | ? * 及控制字符，
    # Linux/macOS 也拒绝 "/"（目录穿越）。旧代码直接 f-string 拼接，含 "/" 的 name
    # 会让 installer_path 指向一个不存在的嵌套目录（root/"build"/"a/b-V1_x"），
    # 后续 _windows/_linux 的 os.replace 在写文件前因父目录不存在而崩，或在
    # Windows 上静默写到非预期的嵌套路径。
    for field, value in (("name", settings.project.name), ("version", settings.project.version)):
        if any(c in value for c in '/\\:*?"<>|\x00'):
            raise PackagingError(f"[project] {field} 含非法文件名字符（'/' 或 Windows 保留字符），已拒绝")
    return root / "build" / f"{settings.project.name}-V{settings.project.version}_{suffix}"


def create_installer(root: Path, settings: Settings) -> Path:
    system = platform.system()
    # 0.2.66: dispatch through the packaging-format registry; each format's
    # build() delegates to the SAME builder function it always did.
    from .packaging_plugin import find_format_plugin

    if system == "Linux":
        plugin = find_format_plugin("Linux", _linux_format(settings))
    elif system == "Windows":
        plugin = find_format_plugin("Windows", "windows")
    elif system == "Darwin":
        plugin = find_format_plugin("Darwin", "macos")
    else:
        raise PackagingError(f"不支持的平台: {system}")
    if plugin is None:  # pragma: no cover - built-ins always cover these
        raise PackagingError(f"未注册的打包格式: {system}/{_linux_format(settings) if system == 'Linux' else ''}")
    result = plugin.build(root, settings)
    errors = verify_installer(result, system)
    if errors:
        raise PackagingError("安装包验证失败: " + "; ".join(errors))
    return result


def verify_installer(path: Path, system: Optional[str] = None) -> List[str]:
    current = system or platform.system()
    errors: List[str] = []
    if not path.is_file():
        return [f"文件不存在: {path}"]
    if path.stat().st_size < 1024:
        errors.append("文件异常小")
    header = path.read_bytes()[:8]
    if current == "Windows" and not header.startswith(b"MZ"):
        errors.append("Windows 安装包缺少 MZ 文件头")
    if current == "Linux" and not header.startswith(b"!<arch>\n"):
        # 0.2.55: an AppImage is an ELF runtime prepended to squashfs, and
        # 0.2.56 an RPM carries the RPM magic — neither is `!<arch>`. Accept all
        # three, else the new formats could never pass their own verification.
        if not header.startswith(b"\x7fELF") and header[:4] != b"\xed\xab\xee\xdb":
            errors.append("安装包文件头无效（期望 deb 的 !<arch>、AppImage 的 ELF 或 RPM 魔数）")
    if current == "Darwin":
        hdiutil = shutil.which("hdiutil")
        if not hdiutil:
            errors.append("找不到 hdiutil")
        elif subprocess.run([hdiutil, "verify", str(path)], capture_output=True, check=False).returncode:
            errors.append("hdiutil verify 未通过")
    # 0.2.66: format-private checks. Built-ins return [] (their header logic is
    # the shared one above); a third-party format plugin's verify() adds its
    # own constraints on top. A plugin error must never raise into the caller.
    try:
        from .packaging_plugin import iter_format_plugins
        for plugin in iter_format_plugins():
            if path.name.endswith(plugin.output_suffix):
                errors.extend(plugin.verify(path))
                break
    except Exception:  # pragma: no cover - a broken plugin verify must not fail a good build
        pass
    return errors


def _macos(root: Path, settings: Settings) -> Path:
    app = root / "build" / f"{settings.project.name}.app"
    if not app.is_dir():
        raise PackagingError(f"找不到 macOS 应用: {app}")
    background = settings.asset_dir / "dmg-background.png"
    icon = settings.asset_dir / "logo.icns"
    for path in (background, icon):
        if not path.is_file():
            raise PackagingError(f"缺少 DMG 资源: {path}")
    output = installer_path(root, settings, "Darwin")
    output.unlink(missing_ok=True)
    config = root / "build" / "cache" / "dmg_settings.py"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(
        "files = [%r]\n" % str(app)
        + "symlinks = {'Applications': '/Applications'}\n"
        + "icon_locations = {%r: (160, 140), 'Applications': (430, 140)}\n" % app.name
        + "window_rect = ((200, 200), (590, 416))\n"
        + "icon_size = 72\ntext_size = 12\n"
        + "badge_icon = %r\nbackground = %r\n" % (str(icon), str(background)),
        encoding="utf-8",
    )
    _run([sys.executable, "-m", "dmgbuild", "-s", str(config), f"{settings.project.name} V{settings.project.version}", str(output)], root)
    return output


def _windows(root: Path, settings: Settings) -> Path:
    app_dir = root / "build" / settings.project.name
    executable = app_dir / f"{settings.project.name}.exe"
    if not executable.is_file():
        raise PackagingError(f"找不到 Windows 应用: {executable}")
    iscc = _find_iscc()
    if iscc is None:
        raise PackagingError("找不到 Inno Setup 6（ISCC.exe），请先安装后再执行 forge build")
    output = installer_path(root, settings, "Windows")
    iss = root / "build" / "cache" / "installer.iss"
    iss.parent.mkdir(parents=True, exist_ok=True)

    # 0.2.39：打包前先校验图标/可执行文件在场。旧代码径直生成 ISS 并交给 ISCC，
    # 缺 logo.ico 时安装程序要到 ISCC 阶段才以一句难懂的 "Cannot open file"
    # 收场——而 create_spec() 对自家图标早有 `缺少打包图标` 的预检，两处口径不一致。
    for _label, _path in (
        ("应用可执行文件", executable),
        ("Windows 图标", settings.asset_dir / "logo.ico"),
    ):
        if not _path.is_file():
            raise PackagingError(f"缺少 {_label}: {_path}")

    def q(value: object) -> str:
        # 0.2.2：Inno Setup 预处理器里 & 是转义字符（& 后跟一字符会被吃掉），
        # 且 #define 字符串内 " 需双写。先转 & 再转 "（顺序不可反：先转 " 会引入
        # 新 & 被二次误伤；先转 & 保证 " 转义产物里的双引号不被再转）。
        return str(value).replace("&", "&amp;").replace('"', '""')

    iss.write_text(f'''#define MyAppName "{q(settings.project.name)}"
#define MyAppVersion "{q(settings.project.version)}"
#define MyAppPublisher "{q(settings.project.developer)}"
#define MyAppURL "{q(settings.project.website)}"
#define MyAppExeName "{q(settings.project.name)}.exe"
[Setup]
AppId={{{{{q(settings.project.windows_app_id)}}}
AppName={{#MyAppName}}
AppVersion={{#MyAppVersion}}
AppPublisher={{#MyAppPublisher}}
AppPublisherURL={{#MyAppURL}}
DefaultDirName={{autopf}}\\{{#MyAppName}}
PrivilegesRequired=lowest
OutputDir={q(root / "build")}
OutputBaseFilename={q(output.stem)}
SetupIconFile={q(settings.asset_dir / "logo.ico")}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "{{cm:CreateDesktopIcon}}"; Flags: unchecked
[Files]
Source: "{q(app_dir)}\\*"; DestDir: "{{app}}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{{autoprograms}}\\{{#MyAppName}}"; Filename: "{{app}}\\{{#MyAppExeName}}"
Name: "{{autodesktop}}\\{{#MyAppName}}"; Filename: "{{app}}\\{{#MyAppExeName}}"; Tasks: desktopicon
[Run]
Filename: "{{app}}\\{{#MyAppExeName}}"; Flags: nowait postinstall skipifsilent
''', encoding="utf-8-sig")
    _run([str(iscc), "/Qp", str(iss)], root)
    return output


def _find_iscc() -> Optional[Path]:
    direct = shutil.which("ISCC.exe") or shutil.which("iscc")
    if direct:
        return Path(direct)
    for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if base:
            candidate = Path(base) / "Inno Setup 6" / "ISCC.exe"
            if candidate.is_file():
                return candidate
    return None


def _linux(root: Path, settings: Settings) -> Path:
    # 0.2.2：control / .desktop 是逐行解析的，Name/Description/Maintainer 行含
    # 换行会截断后续字段、注入额外 control 行。打包路径必须单行（与 0.2.0
    # Settings._single_line 同口径，但作用于打包而非 Settings.load——后者允许
    # description 多行，打包时强制收敛）。先校验，再去找可执行文件。
    for _field, _value in (("name", settings.project.name),
                            ("description", settings.project.description),
                            ("developer", settings.project.developer)):
        if any(c in _value for c in "\n\r\0"):
            raise PackagingError(f"[project] {_field} 必须是单行文本（含换行，已拒绝）")
    executable = root / "build" / settings.project.name
    if not executable.is_file():
        raise PackagingError(f"找不到 Linux 应用: {executable}")
    # 0.2.39：与 _windows 同口径的图标预检——旧代码直到 dpkg 构建阶段才因缺
    # logo.png 失败。与 _macos 的「缺少 DMG 资源」写法一致。
    linux_icon = settings.asset_dir / "logo.png"
    if not linux_icon.is_file():
        raise PackagingError(f"缺少 Linux 图标: {linux_icon}")
    dpkg = shutil.which("dpkg-deb")
    if not dpkg:
        raise PackagingError("找不到 dpkg-deb，请先安装 dpkg-dev")
    stage = root / "build" / "cache" / "deb" / settings.project.slug
    if stage.exists():
        shutil.rmtree(stage)
    binary_dir = stage / "opt" / settings.project.slug / "bin"
    desktop_dir = stage / "usr/share/applications"
    icon_dir = stage / "usr/share/icons/hicolor/128x128/apps"
    control_dir = stage / "DEBIAN"
    for path in (binary_dir, desktop_dir, icon_dir, control_dir):
        path.mkdir(parents=True, exist_ok=True)
    shutil.copy2(executable, binary_dir / settings.project.slug)
    shutil.copy2(settings.asset_dir / "logo.png", icon_dir / f"{settings.project.slug}.png")
    architecture = "arm64" if platform.machine().lower() in {"arm64", "aarch64"} else "amd64"
    (control_dir / "control").write_text(
        f"Package: {settings.project.slug}\nVersion: {settings.project.version}\nSection: utils\nPriority: optional\nArchitecture: {architecture}\nMaintainer: {settings.project.developer}\nDescription: {settings.project.description or settings.project.name}\n",
        encoding="utf-8",
    )
    (desktop_dir / f"{settings.project.slug}.desktop").write_text(
        f"[Desktop Entry]\nName={settings.project.name}\nComment={settings.project.description}\nExec=/opt/{settings.project.slug}/bin/{settings.project.slug}\nIcon={settings.project.slug}\nTerminal=false\nType=Application\nCategories=Utility;\n",
        encoding="utf-8",
    )
    output = installer_path(root, settings, "Linux")
    output.unlink(missing_ok=True)
    _run([dpkg, "--build", "--root-owner-group", str(stage), str(output)], root)
    return output


def _run(command: List[str], root: Path) -> None:
    result = subprocess.run(command, cwd=root, check=False)
    if result.returncode != 0:
        raise PackagingError(f"命令执行失败 ({result.returncode}): {' '.join(command)}")


# ---------------------------------------------------------------------------
# AppImage (0.2.55) — Tauri parity for the Linux target's portable format
# ---------------------------------------------------------------------------

def _appimage(root: Path, settings: Settings) -> Path:
    """Build a portable AppImage (Linux), mirroring Tauri's ``appimage`` target.

    An AppImage is a self-mounting squashfs payload with a bootstrapper runtime
    prepended; the AppDir it wraps must contain

        AppRun                       (executable entry point)
        <slug>.desktop               (in the AppDir ROOT, not usr/share)
        <slug>.png                   (in the AppDir ROOT)
        usr/bin/<slug>               (the payload)
        usr/share/applications/...   (the spec's canonical integration path)

    Unlike deb it needs no root and no dpkg toolchain — the whole point: on
    Arch/Fedora (and in CI images without Debian tools) there is still a
    distributable Linux artifact.

    Same single-line field discipline as ``_linux`` (0.2.2): name/description/
    developer land in line-parsed files, so a newline would inject a fake key.
    """
    for _field, _value in (("name", settings.project.name),
                           ("description", settings.project.description),
                           ("developer", settings.project.developer)):
        if any(c in _value for c in "\n\r\0"):
            raise PackagingError(f"[project] {_field} 必须是单行文本（含换行，已拒绝）")

    executable = root / "build" / settings.project.name
    if not executable.is_file():
        raise PackagingError(f"找不到 Linux 应用: {executable}")
    icon = settings.asset_dir / "logo.png"
    if not icon.is_file():
        raise PackagingError(f"缺少 Linux 图标: {icon}")

    # appimagetool (AppImageKit) is the tool Tauri invokes too. If absent the
    # user gets an actionable message rather than a mid-build crash (0.2.39).
    tool = _find_appimage_tool()
    if tool is None:
        raise PackagingError(
            "找不到 appimagetool（AppImageKit）：从 "
            "https://github.com/AppImage/AppImageKit/releases 下载并放入 PATH，"
            "或在 forge.toml 的 [packaging] 设 linuxFormat = \"deb\" 改用 Deb 打包"
        )

    slug = settings.project.slug
    app_dir = root / "build" / "cache" / "appimage" / f"AppDir-{slug}"
    if app_dir.exists():
        shutil.rmtree(app_dir)
    (app_dir / "usr" / "bin").mkdir(parents=True, exist_ok=True)
    (app_dir / "usr" / "share" / "applications").mkdir(parents=True, exist_ok=True)

    shutil.copy2(executable, app_dir / "usr" / "bin" / slug)
    shutil.copy2(icon, app_dir / f"{slug}.png")

    app_run = app_dir / "AppRun"
    app_run.write_text(_APPRUN.replace("@SLUG@", slug), encoding="utf-8")
    app_run.chmod(0o755)                      # the runtime requires it executable

    entry = (
        _DESKTOP_ENTRY
        .replace("@NAME@", settings.project.name)
        .replace("@COMMENT@", settings.project.description or settings.project.name)
        .replace("@SLUG@", slug)
    )
    desktop = app_dir / f"{slug}.desktop"
    desktop.write_text(entry, encoding="utf-8")
    # canonical integration path (identical content, second copy)
    (app_dir / "usr" / "share" / "applications" / f"{slug}.desktop").write_text(
        entry, encoding="utf-8")

    output = installer_path(root, settings, "Linux")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)
    # ARCH is mandatory for appimagetool: the runtime picks its payload ABI.
    architecture = "aarch64" if platform.machine().lower() in {"arm64", "aarch64"} else "x86_64"
    _run([str(tool), str(app_dir), str(output), architecture], root)
    output.chmod(0o755)                      # an AppImage that cannot run is useless
    return output


def _find_appimage_tool() -> Optional[Path]:
    """Locate appimagetool, mirroring _find_iscc's search strategy."""
    for name in ("appimagetool", "appimagetool-x86_64.AppImage"):
        direct = shutil.which(name)
        if direct:
            return Path(direct)
    # Common install locations for the "download and drop" route.
    for base in (Path.home() / ".local" / "bin", Path("/usr/local/bin"), Path("/opt")):
        for name in ("appimagetool", "appimagetool-x86_64.AppImage"):
            candidate = base / name
            if candidate.is_file():
                return candidate
    return None


# ---------------------------------------------------------------------------
# rpm (0.2.56) — Fedora/RHEL's native package format (Tauri parity)
# ---------------------------------------------------------------------------

def _rpm(root: Path, settings: Settings) -> Path:
    """Build an RPM, mirroring Tauri's ``rpm`` Linux target.

    An RPM is built by ``rpmbuild`` from a spec file whose %install/%files
    stanzas declare the payload. Unlike deb, the build NEEDS a RPM build root
    directory and a topdir layout; 0.2.56 uses ``--define "_topdir ..."`` to
    keep the whole build inside the project's build/cache, exactly like the deb
    staging tree, so nothing lands in the user's home RPM tree.

    The spec's *single-line* discipline mirrors the deb's (0.2.2): every field
    ends up in a line-parsed file, so a newline would inject a fake key.
    """
    for _field, _value in (("name", settings.project.name),
                           ("description", settings.project.description),
                           ("developer", settings.project.developer)):
        if any(c in _value for c in "\n\r\0"):
            raise PackagingError(f"[project] {_field} 必须是单行文本（含换行，已拒绝）")

    executable = root / "build" / settings.project.name
    if not executable.is_file():
        raise PackagingError(f"找不到 Linux 应用: {executable}")
    icon = settings.asset_dir / "logo.png"
    if not icon.is_file():
        raise PackagingError(f"缺少 Linux 图标: {icon}")

    rpmbuild = shutil.which("rpmbuild")
    if not rpmbuild:
        raise PackagingError(
            "找不到 rpmbuild：请安装 rpm-build（Fedora/RHEL："
            "sudo dnf install rpm-build），或在 forge.toml 的 [packaging] 设"
            " linuxFormat = \"deb\"/\"appimage\" 改用其它打包格式"
        )

    slug = settings.project.slug
    topdir = root / "build" / "cache" / "rpm"
    for sub in ("BUILD", "RPMS", "SPECS", "SRPMS", "BUILDROOT", "SOURCES"):
        (topdir / sub).mkdir(parents=True, exist_ok=True)

    # --- payload into %_sourcedir -------------------------------------------
    # 0.2.55's AppImage path copies from the build dir; rpmbuild's sandbox only
    # exposes %{_sourcedir} to %install, so stage the payload there.
    shutil.copy2(executable, topdir / "SOURCES" / settings.project.name)
    shutil.copy2(icon, topdir / "SOURCES" / "logo.png")

    # --- spec file --------------------------------------------------------------
    arch = "aarch64" if platform.machine().lower() in {"arm64", "aarch64"} else "x86_64"
    spec = (
        f"Name: {slug}\n"
        f"Version: {settings.project.version}\n"
        f"Release: 1\n"
        f"Summary: {settings.project.description or settings.project.name}\n"
        f"License: AGPL-3.0-only\n"
        f"BuildArch: {arch}\n"
        "%description\n"
        f"{settings.project.description or settings.project.name}\n"
        "%install\n"
        "mkdir -p %{buildroot}/opt/@" + slug + "@/bin\n"
        "mkdir -p %{buildroot}/usr/share/applications\n"
        "mkdir -p %{buildroot}/usr/share/icons/hicolor/128x128/apps\n"
        "cp %{_sourcedir}/" + settings.project.name + " %{buildroot}/opt/@" + slug + "@/bin/@" + slug + "@\n"
        "cp %{_sourcedir}/logo.png %{buildroot}/usr/share/icons/hicolor/128x128/apps/@" + slug + "@.png\n"
        "cat > %{buildroot}/usr/share/applications/@" + slug + "@.desktop <<'EOF'\n"
        "[Desktop Entry]\n"
        f"Name={settings.project.name}\n"
        f"Comment={settings.project.description}\n"
        f"Exec=/opt/{slug}/bin/{slug}\n"
        f"Icon={slug}\n"
        "Terminal=false\n"
        "Type=Application\n"
        "Categories=Utility;\n"
        "EOF\n"
        "%files\n"
        f"/opt/{slug}/bin/{slug}\n"
        f"/usr/share/applications/{slug}.desktop\n"
        f"/usr/share/icons/hicolor/128x128/apps/{slug}.png\n"
    )
    spec_path = topdir / "SPECS" / f"{slug}.spec"
    spec_path.write_text(spec, encoding="utf-8")

    _run([rpmbuild, "--define", f"_topdir {topdir}", "-bb", str(spec_path)], root)

    output = installer_path(root, settings, "Linux")
    built = topdir / "RPMS" / arch / f"{slug}-{settings.project.version}-1.{arch}.rpm"
    if not built.is_file():
        raise PackagingError(f"rpmbuild 未产出预期文件: {built}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)
    shutil.copy2(built, output)
    return output
