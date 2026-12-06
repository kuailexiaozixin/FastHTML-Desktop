# [adapted from kuailexiaozixin/PPX commands/doctor.py (AGPL-3.0)] Source: kuailexiaozixin/PPX
"""Environment and dependency health check.

The import name and the pip distribution name differ for FastHTML:
import ``fasthtml`` but pip-install ``python-fasthtml``. Query metadata by the
distribution name while reporting under the import name.
"""
from __future__ import annotations

import importlib.metadata as md
import json
import platform
import sys

# import name -> pip distribution name (identical except where noted)
PACKAGES = {
    "fastapi": "fastapi",
    "uvicorn": "uvicorn",
    "pywebview": "pywebview",
    "fastmcp": "fastmcp",
    "pyinstaller": "pyinstaller",
    "fasthtml": "python-fasthtml",  # import fasthtml, pip install python-fasthtml
    "packaging": "packaging",
}


def collect() -> dict:
    packages = {}
    for import_name, distribution in PACKAGES.items():
        try:
            packages[import_name] = md.version(distribution)
        except md.PackageNotFoundError:
            packages[import_name] = None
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
