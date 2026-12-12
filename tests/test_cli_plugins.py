"""0.2.62 — CLI subcommands are now plugins ("any functionality is plugin-ized").

The CLI was the last large surface still not expressed through the plugin
protocol: ``make_parser`` hand-wired five subcommands. 0.2.62 turns them into
first-party CLI command plugins, mirroring 0.2.43's ``Plugin`` shape:

* ``name``      — the subcommand's literal name;
* ``help``      — the short help line in ``forge --help``;
* ``configure(parser)`` — declare arguments;
* ``run(args)``          — return the exit code.

The five built-ins are plugins now, and the argument shapes, help lines, and
exit codes are byte-for-byte the pre-0.2.62 behaviour. Third-party commands
register via :func:`register_cli_command`, validated exactly like 0.2.32's
provider registry (non-empty name, callable hooks, duplicate names refused).

Each test is a mutation check: revert the 0.2.62 change and this file goes red.
"""
from __future__ import annotations

import argparse
import sys

import pytest

from fasthtml_desktop import cli
from fasthtml_desktop.cli_plugin import iter_cli_commands, register_cli_command
from fasthtml_desktop.cli import make_parser, main


@pytest.fixture(autouse=True)
def clean_cli_registry():
    """Keep third-party CLI registrations isolated per test."""
    from fasthtml_desktop import cli_plugin
    saved = list(cli_plugin._CLI_COMMANDS)
    cli_plugin._CLI_COMMANDS.clear()
    yield
    cli_plugin._CLI_COMMANDS.clear()
    cli_plugin._CLI_COMMANDS.extend(saved)


def test_the_five_builtins_are_present():
    assert [c.name for c in iter_cli_commands()] == [
        "new", "doctor", "build", "dev", "icon"]


def test_every_builtin_has_the_plugin_shape():
    for command in iter_cli_commands():
        assert isinstance(command.name, str) and command.name
        assert isinstance(command.help, str) and command.help
        assert callable(command.configure)
        assert callable(command.run)


def test_parser_has_the_five_subcommands():
    parser = make_parser()
    # argparse exposes the registered choices on the subparsers action
    choices = {
        a for a in parser._subparsers._group_actions
    }
    names = set()
    for action in parser._subparsers._group_actions:
        if isinstance(action, argparse._SubParsersAction):
            names.update(action._name_parser_map.keys())
    assert names == {"new", "doctor", "build", "dev", "icon"}


def test_new_parser_still_takes_name_and_directory():
    parser = make_parser()
    args = parser.parse_args(["new", "DemoApp", "--directory", "some/where"])
    assert args.name == "DemoApp"
    assert args.directory == "some/where"
    assert callable(args.handler)


def test_doctor_json_flag_still_present():
    parser = make_parser()
    args = parser.parse_args(["doctor", "--json"])
    assert getattr(args, "json_output") is True


def test_build_console_flag_still_present():
    parser = make_parser()
    args = parser.parse_args(["build", "--console"])
    assert args.console is True


def test_icon_parser_still_requires_source_and_takes_output():
    parser = make_parser()
    args = parser.parse_args(["icon", "logo.png", "--output", "out"])
    assert args.source == "logo.png"
    assert args.output == "out"


# --- third-party plugin registration ----------------------------------------

def test_a_third_party_command_appears_on_the_parser():
    class Hello:
        name, help = "hello", "say hello"

        def configure(self, parser):
            parser.add_argument("name", nargs="?")

        def run(self, args):
            return 0

    register_cli_command(Hello())
    parser = make_parser()
    names = set()
    for action in parser._subparsers._group_actions:
        if isinstance(action, argparse._SubParsersAction):
            names.update(action._name_parser_map.keys())
    assert "hello" in names
    args = parser.parse_args(["hello", "world"])
    assert args.handler is not None


def test_third_party_command_actually_runs(capsys):
    seen = {}

    class Probe:
        name, help = "probe", "probe command"

        def configure(self, parser):
            return None

        def run(self, args):
            seen["ran"] = True
            return 0

    register_cli_command(Probe())
    rc = main(["probe"])
    assert rc == 0
    assert seen.get("ran") is True


def test_duplicate_command_name_is_refused():
    class Same:
        name, help = "doctor", "replacement"
        configure = lambda self, parser: None
        run = lambda self, args: 0

    with pytest.raises(ValueError, match="已存在|重复"):
        register_cli_command(Same())


def test_name_must_be_nonempty():
    class Bad:
        name = ""
        configure = lambda self, parser: None
        run = lambda self, args: 0

    with pytest.raises(ValueError):
        register_cli_command(Bad())


def test_configure_and_run_must_be_callable():
    class Bad:
        name = "x"
        help = "x"
        configure = None
        run = None

    with pytest.raises(ValueError):
        register_cli_command(Bad())


def test_third_party_cannot_squat_an_existing_builtin():
    class Squat:
        name, help = "new", "squat new"
        configure = lambda self, parser: None
        run = lambda self, args: 0

    with pytest.raises(ValueError, match="已存在|重复"):
        register_cli_command(Squat())


def test_existing_cli_error_path_is_unchanged(tmp_path, monkeypatch, capsys):
    """The 0.2.25 one-line failure handling is preserved for built-ins."""
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)
    rc = main(["dev"])
    out = capsys.readouterr().out
    assert rc == 1 and out.startswith("[失败]"), out
    assert "forge.toml" in out
    assert "Traceback" not in out