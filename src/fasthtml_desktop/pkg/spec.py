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


def create_spec(root: Path, settings: Settings, console: bool, template: str | None = None) -> Path:
    """Generate ``build/cache/forge.spec``.

    0.2.67: the TEXT is rendered by a spec-template plugin
    (``pkg/spec_template_plugin.py``); this function keeps the data
    collection half (datas / hidden / icon checks) identical to before.
    ``template`` resolves explicitly > ``[packaging] specTemplate`` >
    built-in ``default``; an unknown name fails listing the available
    templates rather than silently producing a spec the user did not ask for.
    """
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

    # 0.2.140: hidden imports are not just the declared business modules.
    # Run the static preflight (framework lazy optional-extras + project
    # sources) so the frozen app stops failing on pynput/cryptography/etc.
    from .preflight import packaging_hidden_imports
    hidden = packaging_hidden_imports(root, settings)

    from .spec_template_plugin import SpecContext, find_spec_template

    chosen = template
    if chosen is None:
        chosen = str(getattr(getattr(settings, "packaging", None), "spec_template", "") or "")
    plugin = find_spec_template(chosen or None)
    ctx = SpecContext(
        settings=settings, root=root, entry=entry, datas=datas,
        hidden=hidden, system=system, icon=icon, console=console,
    )
    spec_path.write_text(plugin.render(ctx), encoding="utf-8")
    return spec_path
