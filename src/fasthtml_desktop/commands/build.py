# [vendored from kuailexiaozixin/PPX commands/build.py (AGPL-3.0)] Source: kuailexiaozixin/PPX"""
# """Build the application with PyInstaller (vendored from PPX commands/build.py).
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from ..pkg.spec import create_spec
from ..project import find_project_root, load_settings


def run(args: object) -> int:
    root = find_project_root()
    settings = load_settings(root)
    spec = create_spec(root, settings, bool(getattr(args, "console", False)))
    command = [
        sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
        "--distpath", str(root / "build"), "--workpath", str(root / "build" / "cache" / "work"),
        str(spec),
    ]
    result = subprocess.call(command, cwd=root)
    if result:
        return result
    print(f"构建完成: {root / 'build'}")
    return 0
