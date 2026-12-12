# [adapted from kuailexiaozixin/PPX (AGPL-3.0)] Source: https://github.com/kuailexiaozixin/PPX
"""FastHTML-Desktop command line entry point."""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from . import __version__
from .cli_plugin import iter_cli_commands
from .instance import InstanceAlreadyRunning
from .settings import SettingsError


def make_parser() -> argparse.ArgumentParser:
    """Build the ``forge`` argument parser.

    0.2.62: subcommands are now first-party CLI plugins (``cli_plugin.py``),
    so every capability the framework ships — including the developer-facing
    CLI itself — follows one plugin protocol. Built-in commands register
    through the same ``iter_cli_commands()`` path third-party ones use; the
    argument shapes and help lines are unchanged from the pre-0.2.62 parser.
    """
    parser = argparse.ArgumentParser(prog="forge", description="FastHTML-Desktop developer tools")
    parser.add_argument("--version", action="version", version=f"FastHTML-Desktop {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in iter_cli_commands():
        subparser = commands.add_parser(command.name, help=command.help)
        command.configure(subparser)
        subparser.set_defaults(handler=command.run)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = make_parser().parse_args(argv)
    # 0.2.25：把「用户可理解的失败」收敛成一行消息 + 退出码 1。
    # 0.2.24 及之前，`forge dev` 在非项目目录（SettingsError）或二次启动
    # （InstanceAlreadyRunning）时抛**原始 traceback**——14 行堆栈对只想知道
    # 「该进哪个目录 / 应用已在运行」的用户毫无帮助。`forge new` 早就用
    # `[失败] {exc}` 的写法（见 _new），这里把同样的口径铺到全部命令。
    # 只在最外层兜这两类预期错误；未预期异常继续照实抛出（traceback 是诊断信号）。
    try:
        return int(args.handler(args))
    except (SettingsError, InstanceAlreadyRunning) as exc:
        print(f"[失败] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
