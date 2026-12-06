# [vendored from kuailexiaozixin/PPX (AGPL-3.0)] Adapted: package renamed ppx_py -> fasthtml_desktop; attribution preserved.
# Source: https://github.com/kuailexiaozixin/PPX
"""Generate PyInstaller spec inside build/cache (vendored from FastHTML-Desktop)."""
from __future__ import annotations

import platform
from pathlib import Path
from ..settings import Settings


def create_entry(root: Path) -> Path:
    cache = root / "build" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    entry = cache / "forge_entry.py"
    entry.write_text(
        "from fasthtml_desktop.runtime import run_project\n\n"
        "if __name__ == '__main__':\n"
        "    run_project()\n",
        encoding="utf-8",
    )
    return entry


def create_spec(root: Path, settings: Settings, console: bool) -> Path:
    cache = root / "build" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    spec_path = cache / "forge.spec"
    entry = create_entry(root)
    system = platform.system()
    icon_suffix = {"Darwin": "icns", "Windows": "ico"}.get(system, "png")
    icon = settings.asset_dir / f"logo.{icon_suffix}"
    if not icon.is_file():
        raise FileNotFoundError(f"缺少打包图标: {icon}")
    # FastHTML-Desktop is server-rendered: scaffolded apps have NO gui/dist.
    # Frontend build output is optional — package it only when present (vendored
    # from PPX which had a Vue dist and hard-required it; that broke every SSR app).
    datas = [(str(settings.config_path), ".")]
    if settings.frontend_dir.is_dir():
        datas.append((str(settings.frontend_dir), "web"))
    if settings.resource_source_dir.is_dir():
        datas.append((str(settings.resource_source_dir), "resources"))
    # [per fasthtml-desktop skill] FastHTML imports its submodules dynamically; PyInstaller's
    # static analysis misses them, so a bundled app would raise ModuleNotFoundError at runtime
    # (while a naive smoke test that only imports the entry stays falsely green).
    # The PyInstaller spec equivalent of `--collect-submodules fasthtml` is collect_submodules().
    # pywebview is intentionally NOT added here: it ships its own hook that collects webview/lib,
    # js and the platform backends (hand-adding it is explicitly discouraged).
    hidden = list(settings.python.modules)

    if system == "Linux":
        executable = f"""exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name={settings.project.name!r}, debug=False, console={console!r}, icon={str(icon)!r},
)
"""
        bundle = ""
    else:
        executable = f"""exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name={settings.project.name!r}, debug=False, console={console!r}, icon={str(icon)!r},
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, name={settings.project.name!r})
"""
        bundle = ""
        if system == "Darwin":
            bundle = f"""app = BUNDLE(
    coll, name={str(settings.project.name + '.app')!r}, icon={str(icon)!r},
    bundle_identifier={settings.app_id!r}, version={settings.project.version!r},
)
"""
    spec_path.write_text(
        f"""# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
a = Analysis([{str(entry)!r}], pathex=[{str(root)!r}], binaries=[], datas={datas!r},
    hiddenimports={hidden!r} + collect_submodules('fasthtml'),
    hookspath=[], hooksconfig={{}}, runtime_hooks=[],
    excludes=['pygments.formatters.img'], noarchive=False)
pyz = PYZ(a.pure)
{executable}
{bundle}
""",
        encoding="utf-8",
    )
    return spec_path
