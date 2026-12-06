# [adapted from kuailexiaozixin/PPX project.py + commands/doctor.py (AGPL-3.0)] Source: kuailexiaozixin/PPX"""
# """Project root discovery and settings loading.
from __future__ import annotations

from pathlib import Path

from .settings import Settings, SettingsError


def find_project_root(start: Path | None = None) -> Path:
    current = (start or Path.cwd()).resolve()
    for candidate in [current, *current.parents]:
        if (candidate / "forge.toml").is_file():
            return candidate
    raise SettingsError("找不到 forge.toml，请在项目目录运行")


def load_settings(root: Path | None = None) -> Settings:
    root = root or find_project_root()
    return Settings.load(root / "forge.toml")
