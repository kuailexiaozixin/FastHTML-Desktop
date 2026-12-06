# [adapted from kuailexiaozixin/PPX (AGPL-3.0)] Source: https://github.com/kuailexiaozixin/PPX
"""FastHTML-Desktop command line entry point."""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import __version__
from .commands import build, doctor, icon
from .commands.new import run as run_new
from .commands.dev import run as run_dev


def _new(args):
    try:
        target = run_new(getattr(args, "name"), getattr(args, "directory", None))
        print(f"FastHTML-Desktop 项目已创建: {target}")
        print(f"下一步: cd {target.name} && forge dev")
        return 0
    except Exception as exc:
        print(f"[失败] {exc}")
        return 1


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="forge", description="FastHTML-Desktop developer tools")
    parser.add_argument("--version", action="version", version=f"FastHTML-Desktop {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    new_parser = commands.add_parser("new", help="创建桌面应用项目")
    new_parser.add_argument("name")
    new_parser.add_argument("--directory")
    new_parser.set_defaults(handler=_new)

    doctor_parser = commands.add_parser("doctor", help="检查本地环境与依赖")
    doctor_parser.add_argument("--json", action="store_true", dest="json_output")
    doctor_parser.set_defaults(handler=doctor.run)

    build_parser = commands.add_parser("build", help="用 PyInstaller 打包应用")
    build_parser.add_argument("--console", action="store_true")
    build_parser.set_defaults(handler=build.run)

    dev_parser = commands.add_parser("dev", help="启动本地服务与桌面窗口")
    dev_parser.set_defaults(handler=run_dev)

    icon_parser = commands.add_parser("icon", help="从一张方形主图生成三端应用图标")
    icon_parser.add_argument("source", help="至少 512×512 的方形 PNG/JPEG/WebP 图片")
    icon_parser.add_argument("--output", help="输出目录，默认使用 forge.toml 的 paths.assets")
    icon_parser.set_defaults(handler=icon.run)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = make_parser().parse_args(argv)
    return int(args.handler(args))


if __name__ == "__main__":
    raise SystemExit(main())
