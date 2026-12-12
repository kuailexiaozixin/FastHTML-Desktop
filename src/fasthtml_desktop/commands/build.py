# [vendored from kuailexiaozixin/PPX (AGPL-3.0)] Source: https://github.com/kuailexiaozixin/PPX
"""Build the app with the selected build backend, then the platform installer.

0.2.72: the executable-build step is a plugin (``pkg/build_backend_plugin.py``);
the installer tail (``create_installer`` + verification, 0.2.66's format
plugins) is backend-agnostic and stays here. An unknown backend name or an
unavailable backend is a one-line ``[失败]`` + exit 1 (the 0.2.25 discipline),
never a traceback and never a silent PyInstaller fallback.
"""
from __future__ import annotations

from ..pkg.build_backend_plugin import find_build_backend
from ..pkg.installer import create_installer
from ..project import find_project_root, load_settings


def run(args: object) -> int:
    root = find_project_root()
    settings = load_settings(root)
    console = bool(getattr(args, "console", False))

    backend_name = str(getattr(getattr(settings, "packaging", None), "build_backend", "") or "")
    try:
        backend = find_build_backend(backend_name or None)
    except ValueError as exc:
        print(f"[失败] {exc}")
        return 1
    if not backend.available():
        print(f"[失败] 构建后端 {backend.name!r} 在本机不可用"
              f"（{'pip install pyinstaller' if backend.name == 'pyinstaller' else '请安装该后端'}）")
        return 1

    result = backend.build(root, settings, console)
    if result:
        return result
    if console:
        print(f"调试应用已生成: {root / 'build'}")
        return 0
    try:
        installer = create_installer(root, settings)
        print(f"安装包已生成并验证: {installer}")
        return 0
    except Exception as exc:
        print(f"[失败] {exc}")
        return 1
