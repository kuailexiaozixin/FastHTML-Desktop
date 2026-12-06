# [adapted from kuailexiaozixin/PPX commands/doctor.py (AGPL-3.0)] Source: kuailexiaozixin/PPX"""
# """Environment and dependency health check.
from __future__ import annotations

import importlib.metadata as md
import json
import platform
import sys

PACKAGES = ["fastapi", "uvicorn", "pywebview", "fastmcp", "pyinstaller", "fasthtml", "packaging"]


def collect() -> dict:
    packages = {}
    for name in PACKAGES:
        try:
            packages[name] = md.version(name)
        except md.PackageNotFoundError:
            packages[name] = None
    return {"python": sys.version.split()[0], "platform": platform.system(), "packages": packages}


def run(args: object) -> int:
    data = collect()
    if getattr(args, "json_output", False):
        print(json.dumps(data, indent=2))
        return 0
    print(f"Python {data['python']} on {data['platform']}")
    for name, version in data["packages"].items():
        print(f"  [{'OK' if version else '--'}] {name}: {version or '未安装'}")
    return 0
