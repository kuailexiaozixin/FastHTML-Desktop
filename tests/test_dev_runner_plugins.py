"""0.2.73 — dev-server startup orchestration is a plugin.

Before 0.2.73 `commands/dev.py` hard-called
`create_application(settings).run(dev=True)`: the dev startup was welded into
the CLI command. This round turns it into ordinary dev-runner plugins
(DefaultDevRunner reproducing the historical call byte-for-byte).

The 0.2.25 failure surface is preserved: SettingsError /
InstanceAlreadyRunning still reach cli.main's one-line handler; an unknown
runner name is a one-line [失败] + exit 1 here (never a traceback, never a
silent default).

Each test is a mutation check: revert the 0.2.73 change and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.commands import dev as dev_cmd
from fasthtml_desktop.commands.dev_runner_plugin import (
    DefaultDevRunner,
    DevRunnerPlugin,
    find_dev_runner,
    iter_dev_runners,
    register_dev_runner,
)
from fasthtml_desktop.plugin import Plugin


@pytest.fixture(autouse=True)
def clean_runner_registry():
    from fasthtml_desktop.commands import dev_runner_plugin as rp
    saved = list(rp._DEV_RUNNERS)
    rp._DEV_RUNNERS.clear()
    yield
    rp._DEV_RUNNERS.clear()
    rp._DEV_RUNNERS.extend(saved)


class _FakeRunner(DevRunnerPlugin):
    name = "fake"

    def __init__(self, code=0):
        self._code = code
        self.calls: list[tuple] = []

    def run(self, root, settings):
        self.calls.append((root, settings))
        return self._code


@pytest.fixture
def project(tmp_path, monkeypatch):
    cfg = tmp_path / "forge.toml"
    cfg.write_text(
        '[project]\nname="DV"\nslug="dv"\nversion="1.0.0"\n'
        'identifier="com.x.dv"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(dev_cmd, "find_project_root", lambda: tmp_path)
    return tmp_path, cfg


def _with_runner_cfg(cfg, name: str) -> None:
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + f'\n[packaging]\ndevRunner = "{name}"\n',
                   encoding="utf-8")


# --- the built-in -----------------------------------------------------------------

def test_default_is_the_first_registered_runner():
    names = [p.name for p in iter_dev_runners()]
    assert names[0] == "default", names
    assert isinstance(iter_dev_runners()[0], Plugin)


def test_default_runner_reproduces_the_historical_call(monkeypatch):
    """DefaultDevRunner.run must be create_application(s).run(dev=True) + 0."""
    import fasthtml_desktop.runtime as runtime_mod

    seen = {}

    class _App:
        def run(self, *, dev=False, chrome=None, icon=None):
            seen["dev"] = dev

    monkeypatch.setattr(runtime_mod, "create_application",
                        lambda settings, asgi_app=None: _App())
    rc = DefaultDevRunner().run(None, object())
    assert rc == 0 and seen["dev"] is True


def test_find_defaults_to_the_builtin():
    assert find_dev_runner().name == "default"
    assert find_dev_runner("").name == "default"


# --- registration -------------------------------------------------------------------

def test_third_party_runner_registers():
    fake = _FakeRunner()
    register_dev_runner(fake)
    assert find_dev_runner("fake") is fake
    assert any(p.name == "fake" for p in iter_dev_runners())


def test_duplicate_runner_registration_is_refused():
    register_dev_runner(_FakeRunner())
    with pytest.raises(ValueError, match="已注册"):
        register_dev_runner(_FakeRunner())


def test_squatting_default_is_refused():
    class Squat(DevRunnerPlugin):
        name = "default"

        def run(self, root, settings):
            return 0

    with pytest.raises(ValueError, match="内置"):
        register_dev_runner(Squat())


def test_a_runner_without_run_is_refused_at_call_time():
    class Bare(DevRunnerPlugin):
        name = "bare"

    register_dev_runner(Bare())   # base run exists -> registration ok
    with pytest.raises(NotImplementedError, match="run"):
        find_dev_runner("bare").run(None, None)


def test_unknown_runner_lists_available():
    with pytest.raises(ValueError) as exc:
        find_dev_runner("headless")
    assert "default" in str(exc.value), exc.value


# --- run() wiring ---------------------------------------------------------------------

def test_run_uses_the_selected_runner(project):
    tmp_path, cfg = project
    _with_runner_cfg(cfg, "fake")
    fake = _FakeRunner(code=0)
    register_dev_runner(fake)
    rc = dev_cmd.run(object())
    assert rc == 0
    assert len(fake.calls) == 1
    root_seen, settings_seen = fake.calls[0]
    assert root_seen == tmp_path
    assert settings_seen.project.name == "DV"


def test_run_returns_the_runners_code(project):
    tmp_path, cfg = project
    _with_runner_cfg(cfg, "fake")
    register_dev_runner(_FakeRunner(code=3))
    assert dev_cmd.run(object()) == 3


def test_run_unknown_runner_is_a_one_line_failure(project, capsys):
    tmp_path, cfg = project
    _with_runner_cfg(cfg, "headless")   # not registered
    rc = dev_cmd.run(object())
    out = capsys.readouterr().out
    assert rc == 1 and out.startswith("[失败]"), out
    assert "headless" in out and "default" in out, out
    assert "Traceback" not in out


def test_run_without_config_uses_the_default_runner(project, monkeypatch):
    import fasthtml_desktop.runtime as runtime_mod
    tmp_path, cfg = project
    seen = {}

    class _App:
        def run(self, *, dev=False, chrome=None, icon=None):
            seen["dev"] = dev

    monkeypatch.setattr(runtime_mod, "create_application",
                        lambda settings, asgi_app=None: _App())
    rc = dev_cmd.run(object())
    assert rc == 0 and seen["dev"] is True


# --- settings parse ---------------------------------------------------------------------

def test_dev_runner_parsed_from_config(project):
    tmp_path, cfg = project
    _with_runner_cfg(cfg, "fake")
    from fasthtml_desktop.settings import Settings
    assert Settings.load(cfg).packaging.dev_runner == "fake"


def test_dev_runner_must_be_a_string(project):
    tmp_path, cfg = project
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[packaging]\ndevRunner = 42\n', encoding="utf-8")
    from fasthtml_desktop.settings import Settings, SettingsError
    with pytest.raises(SettingsError, match="devRunner"):
        Settings.load(cfg)


def test_dev_runner_defaults_to_empty(project):
    tmp_path, cfg = project
    from fasthtml_desktop.settings import Settings
    assert Settings.load(cfg).packaging.dev_runner == ""


def test_dev_runner_in_known_registry():
    import fasthtml_desktop.settings as st
    assert "devRunner" in st._KNOWN_TABLES["packaging"]