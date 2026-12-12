"""Application factories as plugins (0.2.75 — "any functionality is plugin-ized").

Before 0.2.75 ``runtime.create_application`` was a plain function: project-root
sys.path insertion, ``Application`` construction, business-module import and
registration — all welded. A project needing a different bootstrap (a custom
Application subclass, pre-registration of services, a different module-loading
policy) had to reimplement ``run_project`` wholesale.

This module turns the factory into an ordinary plugin, mirroring the previous
stations (0.2.72/0.2.73/0.2.74):

* :class:`AppFactoryPlugin` — ``create(settings, asgi_app=None) -> Application``;
* :class:`DefaultAppFactory` — the built-in, reproducing the historical body
  byte-for-byte;
* :func:`register_app_factory` / :func:`find_app_factory` — the registry, with
  the same validation (plugin protocol, callable ``create``, NO duplicates,
  the built-in ``default`` cannot be squatted) and unknown-name resolution
  that LISTS the available factories.

``runtime.create_application`` delegates to the selected factory
(``[packaging] appFactory`` > ``default``); an unknown name fails listing the
available factories — never a silent fallback to a bootstrap the user did
not ask for. ``run_project`` is unchanged (it calls ``create_application``).
"""
from __future__ import annotations

from typing import Any

from .plugin import Plugin


class AppFactoryPlugin(Plugin):
    """A factory that builds a configured ``Application``."""

    def create(self, settings: Any, asgi_app: Any = None) -> Any:
        """Build the Application for *settings* (registering business modules)."""
        raise NotImplementedError(
            f"{type(self).__name__} 必须实现 create(settings, asgi_app=None)"
        )


class DefaultAppFactory(AppFactoryPlugin):
    """The built-in factory — the historical ``create_application`` body."""

    name = "default"

    def create(self, settings: Any, asgi_app: Any = None) -> Any:
        import importlib
        import sys

        from .application import Application

        root = str(settings.project_root)
        if root not in sys.path:
            sys.path.insert(0, root)
        application = Application(settings, asgi_app=asgi_app)
        for module_name in settings.python.modules:
            try:
                module = importlib.import_module(module_name)
            except Exception as exc:
                raise RuntimeError(f"无法导入业务 API 模块 {module_name}: {exc}") from exc
            application.register_api(module)
        return application


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_BUILTIN_APP_FACTORIES: tuple[AppFactoryPlugin, ...] = (DefaultAppFactory(),)
_APP_FACTORIES: list[AppFactoryPlugin] = []


def register_app_factory(plugin: Any) -> None:
    """Register a third-party app factory (0.2.32 discipline).

    The plugin protocol is validated and ``create`` must be callable; a
    duplicate name or squatting the built-in ``default`` is refused outright.
    """
    from .plugin import validate_plugin

    namespace = validate_plugin(plugin)
    if not callable(getattr(plugin, "create", None)):
        raise ValueError(f"应用工厂插件 {namespace!r} 必须提供 create(settings, asgi_app=None)")
    if namespace == "default":
        raise ValueError("应用工厂名 'default' 已被内建占用（蹲占内置工厂，已拒绝）")
    if any(p.name == namespace for p in iter_app_factories()):
        raise ValueError(f"应用工厂已注册: {namespace}（重复注册会覆盖上一个，已拒绝）")
    _APP_FACTORIES.append(plugin)


def iter_app_factories() -> list[AppFactoryPlugin]:
    """Every app factory: builtins first, then registered third-party."""
    return list(_BUILTIN_APP_FACTORIES) + list(_APP_FACTORIES)


def find_app_factory(name: str | None = None) -> AppFactoryPlugin:
    """Resolve a factory by name (None/"" -> the built-in default).

    An unknown name raises listing the available factories — a typo'd factory
    must never silently bootstrap differently than the user asked for.
    """
    wanted = (name or "default").strip() or "default"
    for plugin in iter_app_factories():
        if plugin.name == wanted:
            return plugin
    available = [p.name for p in iter_app_factories()]
    raise ValueError(f"未知的应用工厂: {wanted!r}；可用工厂：{available}")