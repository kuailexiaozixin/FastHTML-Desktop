"""Dev-server runners as plugins (0.2.73 — "any functionality is plugin-ized").

Before 0.2.73 ``commands/dev.py`` hard-calls
``create_application(settings).run(dev=True)``: the dev-mode startup
orchestration (window + server + event loop) was welded into the CLI command,
so a project that needs a different dev loop (headless server only, a custom
window factory, a hot-reload wrapper) had to fork the command.

This module turns dev startup into ordinary plugins, mirroring 0.2.72's build
backends:

* :class:`DevRunnerPlugin` — ``run(root, settings) -> int``;
* :class:`DefaultDevRunner` — the built-in, reproducing the historical call
  byte-for-byte;
* :func:`register_dev_runner` / :func:`find_dev_runner` — the registry, with
  the same validation as every other station (non-empty name, callable
  ``run``, NO duplicates, the built-in ``default`` cannot be squatted) and
  unknown-name resolution that LISTS the available runners.

Selection: ``[packaging] devRunner`` in forge.toml (type-checked at load,
existence at run time — runners may be registered by third-party code).
``commands/dev.run`` keeps the one-line ``[失败]`` failure surface (0.2.25):
an unknown runner prints the available list and exits 1, never a traceback
and never a silent default.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from ..plugin import Plugin


class DevRunnerPlugin(Plugin):
    """One way to start the dev-mode app (server + window + event loop)."""

    def run(self, root: Path, settings: Any) -> int:
        """Start the app in dev mode; return the exit code (0 = normal exit)."""
        raise NotImplementedError(
            f"{type(self).__name__} 必须实现 run(root, settings)"
        )


class DefaultDevRunner(DevRunnerPlugin):
    """The built-in runner — the historical ``create_application(...).run``."""

    name = "default"

    def run(self, root: Path, settings: Any) -> int:
        from ..runtime import create_application

        create_application(settings).run(dev=True)
        return 0


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_BUILTIN_DEV_RUNNERS: tuple[DevRunnerPlugin, ...] = (DefaultDevRunner(),)
_DEV_RUNNERS: list[DevRunnerPlugin] = []


def register_dev_runner(plugin: Any) -> None:
    """Register a third-party dev runner (0.2.32 discipline).

    The plugin protocol is validated and ``run`` must be callable; a duplicate
    name or squatting the built-in ``default`` is refused outright.
    """
    from ..plugin import validate_plugin

    namespace = validate_plugin(plugin)
    if not callable(getattr(plugin, "run", None)):
        raise ValueError(f"dev runner 插件 {namespace!r} 必须提供 run(root, settings)")
    if namespace == "default":
        raise ValueError("dev runner 名 'default' 已被内建占用（蹲占内置 runner，已拒绝）")
    if any(p.name == namespace for p in iter_dev_runners()):
        raise ValueError(f"dev runner 已注册: {namespace}（重复注册会覆盖上一个，已拒绝）")
    _DEV_RUNNERS.append(plugin)


def iter_dev_runners() -> list[DevRunnerPlugin]:
    """Every dev runner: builtins first, then registered third-party."""
    return list(_BUILTIN_DEV_RUNNERS) + list(_DEV_RUNNERS)


def find_dev_runner(name: str | None = None) -> DevRunnerPlugin:
    """Resolve a runner by name (None/"" -> the built-in default).

    An unknown name raises listing the available runners — a typo'd runner
    must never silently start the default dev loop the user did not ask for.
    """
    wanted = (name or "default").strip() or "default"
    for plugin in iter_dev_runners():
        if plugin.name == wanted:
            return plugin
    available = [p.name for p in iter_dev_runners()]
    raise ValueError(f"未知的 dev runner: {wanted!r}；可用 runner：{available}")