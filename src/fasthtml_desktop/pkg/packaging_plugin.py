"""Packaging format plugins (0.2.66 — "any functionality is plugin-ized").

Before 0.2.66 the installer formats were a hand-dispatched chain inside
``installer.py`` (deb / appimage / rpm / windows / macos chosen by if/elif, the
filesuffix by a dict). Adding a format meant editing that chain.

This module turns each format into an ordinary plugin, mirroring 0.2.43's
shape:

* ``platform``      — the OS the format targets (``"Linux"`` / ``"Windows"``
  / ``"Darwin"``);
* ``format_name``   — the format's identifier (``"deb"``, ``"appimage"``,
  ``"rpm"``, ``"windows"``, ``"macos"``);
* ``output_suffix`` — what ``installer_path`` appends (``"Linux.rpm"``, …);
* ``build(root, settings)`` — produce the artifact (the existing builders,
  unchanged);
* ``verify(path)``  — format-private checks on top of the generic ones
  (default: none).

Registration validates like every other registry here (0.2.32 discipline):
non-empty platform/format/suffix strings, callable ``build``/``verify``, and
NO duplicate ``(platform, format_name)`` — squatting a built-in is refused
outright, because silently replacing a built-in format would change what
``forge build`` produces for every existing app.

The builders themselves are unchanged — ``installer.py`` delegates to them
through this registry, so the dispatch is now data, not a chain.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..plugin import Plugin


class PackagingFormatPlugin(Plugin):
    """One installer output format for one platform."""

    #: The platform this format targets ("Linux" / "Windows" / "Darwin").
    platform: str = ""
    #: The format identifier ("deb" / "appimage" / "rpm" / "windows" / "macos").
    format_name: str = ""
    #: The installer filename suffix ``installer_path`` appends.
    output_suffix: str = ""

    def build(self, root: Path, settings: Any) -> Path:
        """Produce the installer artifact and return its path."""
        raise NotImplementedError(
            f"{type(self).__name__} 必须实现 build(root, settings)"
        )

    def verify(self, path: Path) -> list[str]:
        """Format-specific checks; return error strings (empty = ok)."""
        return []


# ---------------------------------------------------------------------------
# The five first-party formats (delegating to the existing builders)
# ---------------------------------------------------------------------------

class _DebFormat(PackagingFormatPlugin):
    name = "deb"
    platform, format_name, output_suffix = "Linux", "deb", "Linux.deb"

    def build(self, root, settings):
        from .installer import _linux
        return _linux(root, settings)


class _AppImageFormat(PackagingFormatPlugin):
    name = "appimage"
    platform, format_name, output_suffix = "Linux", "appimage", "Linux.AppImage"

    def build(self, root, settings):
        from .installer import _appimage
        return _appimage(root, settings)


class _RpmFormat(PackagingFormatPlugin):
    name = "rpm"
    platform, format_name, output_suffix = "Linux", "rpm", "Linux.rpm"

    def build(self, root, settings):
        from .installer import _rpm
        return _rpm(root, settings)


class _WindowsFormat(PackagingFormatPlugin):
    name = "windows"
    platform, format_name, output_suffix = "Windows", "windows", "Windows.exe"

    def build(self, root, settings):
        from .installer import _windows
        return _windows(root, settings)


class _MacosFormat(PackagingFormatPlugin):
    name = "macos"
    platform, format_name, output_suffix = "Darwin", "macos", "macOS.dmg"

    def build(self, root, settings):
        from .installer import _macos
        return _macos(root, settings)


# The singleton built-ins — order matters for error messages and iteration.
_BUILTIN_FORMAT_PLUGINS: tuple[PackagingFormatPlugin, ...] = (
    _DebFormat(), _AppImageFormat(), _RpmFormat(), _WindowsFormat(), _MacosFormat(),
)
_BUILTIN_KEYS: frozenset[tuple[str, str]] = frozenset(
    (p.platform, p.format_name) for p in _BUILTIN_FORMAT_PLUGINS
)

_FORMAT_PLUGINS: list[PackagingFormatPlugin] = []


def register_format_plugin(plugin: Any) -> None:
    """Register a third-party packaging format plugin.

    Validated like every other registry in this framework (non-empty strings,
    callable hooks, no duplicates, built-ins cannot be squatted).
    """
    from ..plugin import validate_plugin

    namespace = validate_plugin(plugin)
    platform = getattr(plugin, "platform", "")
    fmt = getattr(plugin, "format_name", "")
    suffix = getattr(plugin, "output_suffix", "")
    for field, value in (("platform", platform), ("format_name", fmt),
                         ("output_suffix", suffix)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"打包格式插件 {namespace!r} 的 {field} 必须是非空字符串")
    if not callable(getattr(plugin, "build", None)):
        raise ValueError(f"打包格式插件 {namespace!r} 必须提供 build(root, settings)")
    if not callable(getattr(plugin, "verify", None)):
        raise ValueError(f"打包格式插件 {namespace!r} 的 verify 必须是可调用的")
    key = (platform.strip(), fmt.strip())
    if key in _BUILTIN_KEYS:
        raise ValueError(
            f"打包格式 {key} 已被内建插件占用（蹲占内建格式名，已拒绝）"
        )
    if any((p.platform, p.format_name) == key for p in _FORMAT_PLUGINS):
        raise ValueError(f"打包格式已注册: {key}（重复注册会覆盖上一个，已拒绝）")
    _FORMAT_PLUGINS.append(plugin)


def iter_format_plugins() -> list[PackagingFormatPlugin]:
    """Every format plugin: builtins first, then registered third-party."""
    return list(_BUILTIN_FORMAT_PLUGINS) + list(_FORMAT_PLUGINS)


def find_format_plugin(platform: str, format_name: str) -> PackagingFormatPlugin | None:
    """The plugin for ``(platform, format_name)``, or None if unregistered."""
    want = (platform.strip() if isinstance(platform, str) else platform,
            format_name.strip() if isinstance(format_name, str) else format_name)
    for plugin in iter_format_plugins():
        if (plugin.platform, plugin.format_name) == want:
            return plugin
    return None


def output_suffix_for(platform: str, format_name: str) -> str | None:
    """The installer filename suffix registered for a format, or None."""
    plugin = find_format_plugin(platform, format_name)
    return plugin.output_suffix if plugin is not None else None