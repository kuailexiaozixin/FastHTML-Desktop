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
    code = (ROOT / "src/fasthtml_desktop/cli.py").read_text(encoding="utf-8")
    assert 'add_parser("icon"' in code or "add_parser('icon'" in code


def test_cli_icon_handler_calls_icon_run():
    code = (ROOT / "src/fasthtml_desktop/cli.py").read_text(encoding="utf-8")
    assert "icon.run" in code or "from .commands.icon import run" in code
