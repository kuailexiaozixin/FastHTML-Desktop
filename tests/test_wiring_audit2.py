"""Prove-It: the second self-audit found two vendored-but-unwired capabilities:
(1) build.py never calls create_installer, so installer.py is dead code;
(2) commands/icon.py is never registered as a CLI subcommand.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_build_wires_create_installer():
    path = ROOT / "src/fasthtml_desktop/commands/build.py"
    code = path.read_text(encoding="utf-8")
    assert "create_installer" in code, "build.py must call create_installer after PyInstaller"
    # and it must actually be an import, not just a comment
    tree = ast.parse(code)
    names = [n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert "create_installer" in names, "create_installer is imported but never called"


def test_cli_has_icon_subcommand():
    """`icon` is wired as a CLI subcommand.

    0.2.62 moved the subcommand registration out of cli.py into
    cli_plugin.py (the CLI became plugin-ised); the assertion follows the
    registration: `iter_cli_commands()` must offer it, and the parser must
    expose it with a `source` argument. Kept as a wiring check because the
    original audit found commands/icon.py was dead code.
    """
    from fasthtml_desktop.cli_plugin import iter_cli_commands
    from fasthtml_desktop.cli import make_parser

    names = [c.name for c in iter_cli_commands()]
    assert "icon" in names, f"icon is not registered as a CLI subcommand: {names}"

    parser = make_parser()
    args = parser.parse_args(["icon", "logo.png"])
    assert args.source == "logo.png"


def test_cli_icon_handler_calls_icon_run(tmp_path, monkeypatch, capsys):
    """The icon subcommand's handler IS commands.icon.run's behaviour — proven by
    running it: a real invocation must reach icon.run (and its failure surface),
    not a stub."""
    from fasthtml_desktop import cli
    from fasthtml_desktop.commands import icon

    called = {}

    class _RecordingIcon:
        @staticmethod
        def run(args):
            called["ran"] = True
            return 0

    monkeypatch.setattr(icon, "run", _RecordingIcon.run)
    rc = cli.main(["icon", "some.png"])
    assert rc == 0, rc
    assert called.get("ran") is True, "the icon subcommand did not reach icon.run"
