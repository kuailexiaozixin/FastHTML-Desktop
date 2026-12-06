# [adapted from kuailexiaozixin/PPX (AGPL-3.0)] Source: https://github.com/kuailexiaozixin/PPX
"""Framework-owned application bootstrap."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any, Union

from .application import Application
from .settings import Settings


def create_application(settings: Settings, asgi_app: Any = None) -> Application:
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
