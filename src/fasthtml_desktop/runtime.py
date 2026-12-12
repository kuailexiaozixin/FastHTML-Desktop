# [adapted from kuailexiaozixin/PPX (AGPL-3.0)] Source: https://github.com/kuailexiaozixin/PPX
"""Framework-owned application bootstrap."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Union

from .application import Application
from .settings import Settings


def create_application(settings: Settings, asgi_app: Any = None) -> Application:
    """Build the Application via the selected app-factory plugin (0.2.75).

    ``[packaging] appFactory`` selects the factory; the built-in ``default``
    reproduces the historical body exactly (sys.path insertion, construction,
    business-module import + registration). An unknown factory name fails
    listing the available factories.
    """
    from .app_factory_plugin import find_app_factory

    factory_name = str(getattr(getattr(settings, "packaging", None), "app_factory", "") or "")
    return find_app_factory(factory_name or None).create(settings, asgi_app=asgi_app)


def run_project(
    config: Union[str, Path] = "forge.toml",
    *,
    dev: bool = False,
    asgi_app: Any = None,
    chrome: Any = None,
    icon: str | None = None,
) -> None:
    settings = Settings.load(config)
    create_application(settings, asgi_app=asgi_app).run(dev=dev, chrome=chrome, icon=icon)
