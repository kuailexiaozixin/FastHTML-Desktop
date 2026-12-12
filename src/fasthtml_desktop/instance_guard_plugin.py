"""Single-instance guards as plugins (0.2.74 — "any functionality is plugin-ized").

Before 0.2.74 ``Application.__init__`` hard-constructed an ``InstanceLock``
(the OS file-lock, vendored from PPX). A project that needs a different
single-instance strategy — a named mutex for an installer-aware flow, a
socket lock, a no-op for tests/CI — had to bypass the framework entirely.

This module turns the lock factory into ordinary plugins, mirroring the
previous stations (0.2.72/0.2.73):

* :class:`InstanceGuardPlugin` — ``create_lock(path) -> InstanceLock``;
* :class:`FileLockGuard` — the built-in, returning the historical
  ``InstanceLock`` unchanged;
* :func:`register_instance_guard` / :func:`find_instance_guard` — the
  registry, with the same validation (plugin protocol, callable
  ``create_lock``, NO duplicates, the built-in ``default`` cannot be
  squatted) and unknown-name resolution that LISTS the available guards.

Selection: ``[packaging] instanceGuard`` in forge.toml (type-checked at load,
existence at Application construction — a bad name fails construction with
the available list, never a silent fallback to the file lock).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .instance import InstanceLock
from .plugin import Plugin


class InstanceGuardPlugin(Plugin):
    """A factory for single-instance locks."""

    def create_lock(self, path: Path) -> InstanceLock:
        """Create (but do not acquire) the lock at *path*."""
        raise NotImplementedError(
            f"{type(self).__name__} 必须实现 create_lock(path)"
        )


class FileLockGuard(InstanceGuardPlugin):
    """The built-in guard: the OS file lock (``InstanceLock``), unchanged."""

    name = "default"

    def create_lock(self, path: Path) -> InstanceLock:
        return InstanceLock(path)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_BUILTIN_INSTANCE_GUARDS: tuple[InstanceGuardPlugin, ...] = (FileLockGuard(),)
_INSTANCE_GUARDS: list[InstanceGuardPlugin] = []


def register_instance_guard(plugin: Any) -> None:
    """Register a third-party instance guard (0.2.32 discipline).

    The plugin protocol is validated and ``create_lock`` must be callable; a
    duplicate name or squatting the built-in ``default`` is refused outright.
    """
    from .plugin import validate_plugin

    namespace = validate_plugin(plugin)
    if not callable(getattr(plugin, "create_lock", None)):
        raise ValueError(f"单实例守卫插件 {namespace!r} 必须提供 create_lock(path)")
    if namespace == "default":
        raise ValueError("单实例守卫名 'default' 已被内建占用（蹲占内置守卫，已拒绝）")
    if any(p.name == namespace for p in iter_instance_guards()):
        raise ValueError(f"单实例守卫已注册: {namespace}（重复注册会覆盖上一个，已拒绝）")
    _INSTANCE_GUARDS.append(plugin)


def iter_instance_guards() -> list[InstanceGuardPlugin]:
    """Every instance guard: builtins first, then registered third-party."""
    return list(_BUILTIN_INSTANCE_GUARDS) + list(_INSTANCE_GUARDS)


def find_instance_guard(name: str | None = None) -> InstanceGuardPlugin:
    """Resolve a guard by name (None/"" -> the built-in file lock).

    An unknown name raises listing the available guards — a typo'd guard must
    never silently lock a different way than the user asked for.
    """
    wanted = (name or "default").strip() or "default"
    for plugin in iter_instance_guards():
        if plugin.name == wanted:
            return plugin
    available = [p.name for p in iter_instance_guards()]
    raise ValueError(f"未知的单实例守卫: {wanted!r}；可用守卫：{available}")