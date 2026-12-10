# [adapted from kuailexiaozixin/PPX commands/doctor.py (AGPL-3.0)] Source: kuailexiaozixin/PPX
"""Environment and dependency health check.

The import name and the pip distribution name differ for FastHTML:
import ``fasthtml`` but pip-install ``python-fasthtml``. Query metadata by the
distribution name while reporting under the import name.

0.2.4b: also reports the framework itself (``fasthtml_desktop``) and returns a
non-zero exit code from ``run()`` when the framework is missing, so CI gates
on ``forge doctor`` catch a broken or partial install.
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
    # 0.2.4b：报告框架自身。一个损坏/部分卸载的 fasthtml_desktop 是桌面应用
    # 开发者最需要知道的事，旧版 doctor 只查第三方依赖、漏了框架本身。
    # 用 importlib.metadata 读 fasthtml-desktop 发行版的版本；读不到（未安装或
    # 元数据损坏）记 None。放进 packages 表让既有的「逐个打印」循环一并覆盖。
    try:
        framework_version = md.version("fasthtml-desktop")
    except md.PackageNotFoundError:
        framework_version = None
    packages["fasthtml_desktop"] = framework_version
    return {
        "python": sys.version.split()[0],
        "platform": platform.system(),
        "packages": packages,
        "framework": framework_version,
    }


def run(args: object) -> int:
    data = collect()
    if getattr(args, "json_output", False):
        print(json.dumps(data, indent=2))
    else:
        print(f"Python {data['python']} on {data['platform']}")
        for name, version in data["packages"].items():
            print(f"  [{'OK' if version else '--'}] {name}: {version or '未安装'}")
    # 0.2.4b：框架自身缺失时返回非零，让 CI 的门（看 doctor 退出码）能抓住坏安装；
    # 框架在场且版本可读时返回 0。第三方依赖缺失不影响退出码（它们是可选 extra）。
    return 0 if data.get("framework") else 1
