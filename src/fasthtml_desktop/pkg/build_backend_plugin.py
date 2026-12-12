"""Build backends as plugins (0.2.72 — "any functionality is plugin-ized").

Before 0.2.72 ``commands/build.py`` hard-invoked PyInstaller via subprocess:
the executable-build step was welded into the CLI. An app that needs Nuitka,
cx_Freeze, or a bespoke freeze had to fork the framework's build command.

This module turns the executable-build step into ordinary plugins:

* :class:`BuildBackendPlugin` — ``available()`` (honest capability probe) and
  ``build(root, settings, console) -> int`` (the exit code; 0 = success);
* :class:`PyInstallerBackend` — the built-in, reproducing the historical
  invocation byte-for-byte (``python -m PyInstaller --clean --noconfirm
  --distpath/--workpath <spec>`` via ``create_spec``);
* :func:`register_build_backend` — third-party backends, validated like every
  other registry here (non-empty name, callable hooks, NO duplicates, the
  built-in ``pyinstaller`` cannot be squatted);
* :func:`find_build_backend` — resolution that LISTS the available backends
  on an unknown name (never silently falls back to PyInstaller).

The installer tail (``create_installer`` + verification, 0.2.66's format
plugins) stays in ``commands/build.py`` — it is backend-agnostic by design:
whatever produced the runnable artifact, the format registry packages it.

Selection: ``[packaging] buildBackend`` in forge.toml (type-checked at load;
existence at build time, since third-party backends register later).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

from ..plugin import Plugin


class BuildBackendPlugin(Plugin):
    """One executable-build backend (produces the runnable artifact)."""

    def available(self) -> bool:
        """Whether this backend can run on this machine (honest probe)."""
        return True

    def build(self, root: Path, settings: Any, console: bool) -> int:
        """Build the runnable artifact; return the exit code (0 = success)."""
        raise NotImplementedError(
            f"{type(self).__name__} 必须实现 build(root, settings, console)"
        )


class PyInstallerBackend(BuildBackendPlugin):
    """The built-in backend: ``python -m PyInstaller`` over ``create_spec``."""

    name = "pyinstaller"

    def available(self) -> bool:
        import importlib.util

        return importlib.util.find_spec("PyInstaller") is not None

    def build(self, root: Path, settings: Any, console: bool) -> int:
        from .spec import create_spec

        spec = create_spec(root, settings, console)
        command = [
            sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
            "--distpath", str(root / "build"),
            "--workpath", str(root / "build" / "cache" / "work"),
            str(spec),
        ]
        return subprocess.call(command, cwd=root)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_BUILTIN_BUILD_BACKENDS: tuple[BuildBackendPlugin, ...] = (PyInstallerBackend(),)
_BUILD_BACKENDS: list[BuildBackendPlugin] = []


def register_build_backend(plugin: Any) -> None:
    """Register a third-party build backend (0.2.32 discipline).

    The plugin protocol is validated, ``build``/``available`` must be callable,
    and a duplicate name — or squatting the built-in ``pyinstaller`` — is
    refused outright.
    """
    from ..plugin import validate_plugin

    namespace = validate_plugin(plugin)
    if not callable(getattr(plugin, "build", None)):
        raise ValueError(f"构建后端插件 {namespace!r} 必须提供 build(root, settings, console)")
    if not callable(getattr(plugin, "available", None)):
        raise ValueError(f"构建后端插件 {namespace!r} 必须提供 available()")
    if namespace == "pyinstaller":
        raise ValueError("构建后端名 'pyinstaller' 已被内建占用（蹲占内置后端，已拒绝）")
    if any(p.name == namespace for p in iter_build_backends()):
        raise ValueError(f"构建后端已注册: {namespace}（重复注册会覆盖上一个，已拒绝）")
    _BUILD_BACKENDS.append(plugin)


def iter_build_backends() -> list[BuildBackendPlugin]:
    """Every build backend: builtins first, then registered third-party."""
    return list(_BUILTIN_BUILD_BACKENDS) + list(_BUILD_BACKENDS)


def find_build_backend(name: str | None = None) -> BuildBackendPlugin:
    """Resolve a backend by name (None/"" -> the PyInstaller built-in).

    An unknown name raises listing the available backends — a typo'd backend
    must never silently produce a PyInstaller build the user did not ask for.
    """
    wanted = (name or "pyinstaller").strip() or "pyinstaller"
    for plugin in iter_build_backends():
        if plugin.name == wanted:
            return plugin
    available = [p.name for p in iter_build_backends()]
    raise ValueError(f"未知的构建后端: {wanted!r}；可用后端：{available}")