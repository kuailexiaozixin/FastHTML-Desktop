# [vendored from kuailexiaozixin/PPX (AGPL-3.0)] Source: https://github.com/kuailexiaozixin/PPX
"""Build the frontend-free app with PyInstaller, then the platform installer.

Verbatim flow from PPX commands/build.py: PyInstaller spec -> build -> (unless
--console) create_installer with verification. Only names/paths renamed.
"""
from __future__ import annotations

import subprocess
import sys

from ..pkg.spec import create_spec
from ..pkg.installer import create_installer
from ..project import find_project_root, load_settings


def run(args: object) -> int:
    root = find_project_root()
    settings = load_settings(root)
    console = bool(getattr(args, "console", False))
    spec = create_spec(root, settings, console)
    command = [
        sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
        "--distpath", str(root / "build"), "--workpath", str(root / "build" / "cache" / "work"),
        str(spec),
    ]
    result = subprocess.call(command, cwd=root)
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
