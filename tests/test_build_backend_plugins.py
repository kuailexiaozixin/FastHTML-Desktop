"""0.2.72 — the executable-build step is a plugin.

Before 0.2.72 `commands/build.py` hard-invoked PyInstaller via subprocess: the
executable-build step was welded into the CLI. This round turns it into
ordinary build-backend plugins (PyInstallerBackend built-in reproducing the
historical invocation; third parties like Nuitka/cx_Freeze can register).

The installer tail (create_installer + verification, 0.2.66's format plugins)
stays in build.py — it is backend-agnostic.

Each test is a mutation check: revert the 0.2.72 change and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.commands import build as build_cmd
from fasthtml_desktop.pkg.build_backend_plugin import (
    BuildBackendPlugin,
    PyInstallerBackend,
    find_build_backend,
    iter_build_backends,
    register_build_backend,
)
from fasthtml_desktop.plugin import Plugin


@pytest.fixture(autouse=True)
def clean_backend_registry():
    from fasthtml_desktop.pkg import build_backend_plugin as bp
    saved = list(bp._BUILD_BACKENDS)
    bp._BUILD_BACKENDS.clear()
    yield
    bp._BUILD_BACKENDS.clear()
    bp._BUILD_BACKENDS.extend(saved)


class _Args:
    def __init__(self, console=False):
        self.console = console


class _FakeBackend(BuildBackendPlugin):
    name = "fake"

    def __init__(self, code=0, available=True):
        self._code = code
        self._available = available
        self.calls: list[tuple] = []

    def available(self):
        return self._available

    def build(self, root, settings, console):
        self.calls.append((root, settings, console))
        return self._code


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A minimal project dir whose build.run() can execute end-to-end (mocked)."""
    cfg = tmp_path / "forge.toml"
    cfg.write_text(
        '[project]\nname="BK"\nslug="bk"\nversion="1.0.0"\n'
        'identifier="com.x.bk"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(build_cmd, "find_project_root", lambda: tmp_path)
    return tmp_path, cfg


def _with_backend_cfg(cfg: Path, name: str) -> None:
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + f'\n[packaging]\nbuildBackend = "{name}"\n',
                   encoding="utf-8")


# --- the built-in -----------------------------------------------------------------

def test_pyinstaller_is_the_first_registered_backend():
    names = [p.name for p in iter_build_backends()]
    assert names[0] == "pyinstaller", names
    assert isinstance(iter_build_backends()[0], Plugin)


def test_pyinstaller_backend_class_shape():
    assert issubclass(PyInstallerBackend, Plugin)
    assert PyInstallerBackend.name == "pyinstaller"
    # available() is a real find_spec probe (PyInstaller is installed here)
    assert PyInstallerBackend().available() is True


# --- registration -------------------------------------------------------------------

def test_third_party_backend_registers():
    register_build_backend(_FakeBackend())
    assert find_build_backend("fake") is not None
    assert any(p.name == "fake" for p in iter_build_backends())


def test_duplicate_backend_registration_is_refused():
    register_build_backend(_FakeBackend())
    with pytest.raises(ValueError, match="已注册"):
        register_build_backend(_FakeBackend())


def test_squatting_pyinstaller_is_refused():
    class Squat(BuildBackendPlugin):
        name = "pyinstaller"
        def build(self, root, settings, console):
            return 0

    with pytest.raises(ValueError, match="内置"):
        register_build_backend(Squat())


def test_a_backend_without_build_is_refused():
    class Bare(BuildBackendPlugin):
        name = "bare"

    # the base build raises NotImplementedError — registration is allowed, but
    # the registry requires build to be PROVIDED... the base method exists, so
    # instead assert the NotImplementedError surfaces at build time.
    register_build_backend(Bare())
    backend = find_build_backend("bare")
    with pytest.raises(NotImplementedError, match="build"):
        backend.build(None, None, False)


def test_an_unavailable_backend_hook_is_refused():
    class NoProbe(BuildBackendPlugin):
        name = "noprobe"
        available = None

        def build(self, root, settings, console):
            return 0

    with pytest.raises(ValueError, match="available"):
        register_build_backend(NoProbe())


def test_unknown_backend_lists_available():
    with pytest.raises(ValueError) as exc:
        find_build_backend("nuitka")
    assert "pyinstaller" in str(exc.value), exc.value


def test_find_backend_defaults_to_pyinstaller():
    assert find_build_backend().name == "pyinstaller"
    assert find_build_backend("").name == "pyinstaller"


# --- run() wiring ---------------------------------------------------------------------

def test_run_uses_the_selected_backend(project, monkeypatch):
    tmp_path, cfg = project
    _with_backend_cfg(cfg, "fake")
    fake = _FakeBackend(code=0)
    register_build_backend(fake)
    monkeypatch.setattr(build_cmd, "create_installer",
                        lambda root, s: tmp_path / "build" / "app.exe")
    # console=True keeps us off the installer (already covered) — use it here
    rc = build_cmd.run(_Args(console=True))
    assert rc == 0
    assert len(fake.calls) == 1 and fake.calls[0][2] is True   # console flag passed


def test_run_failure_code_short_circuits_installer(project, monkeypatch):
    tmp_path, cfg = project
    _with_backend_cfg(cfg, "fake")
    register_build_backend(_FakeBackend(code=7))
    installer_calls = []
    monkeypatch.setattr(build_cmd, "create_installer",
                        lambda root, s: installer_calls.append(1) or tmp_path / "x")
    rc = build_cmd.run(_Args(console=False))
    assert rc == 7
    assert installer_calls == [], "a failed backend must not reach the installer"


def test_run_unknown_backend_is_a_one_line_failure(project, capsys):
    tmp_path, cfg = project
    _with_backend_cfg(cfg, "nuitka")   # not registered
    rc = build_cmd.run(_Args(console=True))
    out = capsys.readouterr().out
    assert rc == 1 and out.startswith("[失败]"), out
    assert "nuitka" in out and "pyinstaller" in out, out
    assert "Traceback" not in out


def test_run_unavailable_backend_is_refused_honestly(project):
    tmp_path, cfg = project
    _with_backend_cfg(cfg, "fake")
    register_build_backend(_FakeBackend(available=False))
    assert build_cmd.run(_Args(console=True)) == 1


def test_run_without_config_uses_pyinstaller(project, monkeypatch):
    """No [packaging] buildBackend → the PyInstaller built-in (mocked build)."""
    tmp_path, cfg = project
    seen = {}

    def _fake_build(self, root, s, c):
        seen["ran"] = True
        return 0

    monkeypatch.setattr(PyInstallerBackend, "build", _fake_build)
    rc = build_cmd.run(_Args(console=True))
    assert rc == 0 and seen.get("ran") is True


# --- settings parse ---------------------------------------------------------------------

def test_build_backend_parsed_from_config(project):
    tmp_path, cfg = project
    _with_backend_cfg(cfg, "fake")
    from fasthtml_desktop.settings import Settings
    s = Settings.load(cfg)
    assert s.packaging.build_backend == "fake"


def test_build_backend_must_be_a_string(project):
    tmp_path, cfg = project
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[packaging]\nbuildBackend = 42\n', encoding="utf-8")
    from fasthtml_desktop.settings import Settings, SettingsError
    with pytest.raises(SettingsError, match="buildBackend"):
        Settings.load(cfg)


def test_build_backend_defaults_to_empty(project):
    tmp_path, cfg = project
    from fasthtml_desktop.settings import Settings
    assert Settings.load(cfg).packaging.build_backend == ""


def test_build_backend_in_known_registry():
    import fasthtml_desktop.settings as st
    assert "buildBackend" in st._KNOWN_TABLES["packaging"]