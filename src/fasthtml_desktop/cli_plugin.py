"""CLI subcommands as plugins (0.2.62 — "any functionality is plugin-ized").

The CLI was the last large surface still not expressed through the plugin
protocol: ``make_parser`` hand-wired five subcommands. This module turns them
into first-party CLI command plugins, mirroring 0.2.43's ``Plugin`` shape:

* ``name``      — the subcommand's literal name (`new`, `dev`, ...);
* ``help``      — the short help line shown in ``forge --help``;
* ``configure(parser)`` — declare arguments on the given subparser;
* ``run(args)``          — perform the command, returning its exit code.

The five built-ins live here, so ``forge --help`` output, argument shapes, and
exit codes are byte-for-byte the pre-0.2.62 behaviour. Third-party commands can
be added with :func:`register_cli_command`, validated exactly like 0.2.32's
SDUI providers (non-empty name, callable hooks, duplicate names refused) — a
squatting command name is refused rather than silently replaced.
"""
from __future__ import annotations

from typing import Any, Optional

_CLI_COMMANDS: list[Any] = []
_BUILTIN_NAMES: set[str] = set()


def register_cli_command(command: Any) -> None:
    """Register an additional CLI subcommand plugin.

    Validation mirrors 0.2.32's provider registry (a bad registration must not
    silently damage the CLI surface): non-empty slug name, callable
    ``configure``/``run``, and no name collision — the built-ins are protected
    the same way (0.2.43's collision discipline, applied to the CLI surface).
    """
    name = getattr(command, "name", "")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("CLI 命令必须声明非空的 name 属性")
    name = name.strip()
    for attribute in ("configure", "run"):
        if not callable(getattr(command, attribute, None)):
            raise ValueError(f"CLI 命令 {name!r} 必须提供可调用的 {attribute}()")
    if name in _BUILTIN_NAMES or any(c.name == name for c in _CLI_COMMANDS):
        raise ValueError(f"CLI 命令已存在: {name}（重复注册会覆盖上一个，已拒绝）")
    _CLI_COMMANDS.append(command)


def iter_cli_commands() -> list[Any]:
    """Built-in commands in registration order, then third-party ones."""
    return list(_builtin_cli_commands()) + list(_CLI_COMMANDS)


def _builtin_cli_commands() -> list[Any]:
    """The five first-party subcommands, each an ordinary CLI plugin."""
    from .commands import build, doctor, icon
    from .commands.dev import run as run_dev
    from .commands.new import run as run_new

    commands: list[Any] = []

    class _New:
        name, help = "new", "创建桌面应用项目"

        def configure(self, parser: Any) -> None:
            parser.add_argument("name")
            parser.add_argument("--directory")

        def run(self, args: Any) -> int:
            try:
                target = run_new(getattr(args, "name"), getattr(args, "directory", None))
                print(f"FastHTML-Desktop 项目已创建: {target}")
                print(f"下一步: cd {target.name} && forge dev")
                return 0
            except Exception as exc:
                print(f"[失败] {exc}")
                return 1

    class _Doctor:
        name, help = "doctor", "检查本地环境与依赖"

        def configure(self, parser: Any) -> None:
            parser.add_argument("--json", action="store_true", dest="json_output")

        def run(self, args: Any) -> int:
            return doctor.run(args)

    class _Build:
        name, help = "build", "用 PyInstaller 打包应用"

        def configure(self, parser: Any) -> None:
            parser.add_argument("--console", action="store_true")

        def run(self, args: Any) -> int:
            return build.run(args)

    class _Dev:
        name, help = "dev", "启动本地服务与桌面窗口"

        def configure(self, parser: Any) -> None:
            return None

        def run(self, args: Any) -> int:
            return run_dev(args)

    class _Icon:
        name, help = "icon", "从一张方形主图生成三端应用图标"

        def configure(self, parser: Any) -> None:
            parser.add_argument("source", help="至少 512×512 的方形 PNG/JPEG/WebP 图片")
            parser.add_argument("--output", help="输出目录，默认使用 forge.toml 的 paths.assets")

        def run(self, args: Any) -> int:
            return icon.run(args)

    commands.extend([_New(), _Doctor(), _Build(), _Dev(), _Icon()])
    _BUILTIN_NAMES.clear()
    _BUILTIN_NAMES.update(c.name for c in commands)
    return commands