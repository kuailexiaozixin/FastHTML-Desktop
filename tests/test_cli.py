"""CLI contract — counterpart of wesktop tests/test_cli.py (argparse-adapted).

wesktop used strictcli app.test(); FastHTML-Desktop uses argparse, so we drive
make_parser().parse_args + main() directly and check the doctor collector.
"""

import pytest

from fasthtml_desktop.cli import make_parser, main
from fasthtml_desktop.commands.doctor import collect


def test_parser_help_lists_commands(capsys):
    with pytest.raises(SystemExit) as exc:
        make_parser().parse_args(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for cmd in ("new", "doctor", "build", "dev"):
        assert cmd in out


def test_version_exits_zero(capsys):
    with pytest.raises(SystemExit) as exc:
        make_parser().parse_args(["--version"])
    assert exc.value.code == 0
    assert "FastHTML-Desktop" in capsys.readouterr().out


def test_doctor_collect_reports_python_and_packages():
    data = collect()
    assert "python" in data and "platform" in data
    for pkg in ("fastapi", "uvicorn", "pywebview", "packaging"):
        assert pkg in data["packages"]


def test_doctor_command_json(capsys):
    rc = main(["doctor", "--json"])
    assert rc == 0
    assert '"python"' in capsys.readouterr().out


def test_doctor_command_plain(capsys):
    rc = main(["doctor"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "Python" in out and "pywebview" in out
