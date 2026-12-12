"""Prove-It: build.py's control flow wires the backend + create_installer.
Verify console mode skips installer, normal mode calls it, and a backend
failure short-circuits. All build invocations mocked (no real packaging).

0.2.72: the PyInstaller invocation moved into PyInstallerBackend.build();
the fixture patches the backend method instead of the old subprocess.call
(the intent — console/failure short-circuits — is unchanged).
"""
import pytest

from fasthtml_desktop.commands import build as build_cmd
from fasthtml_desktop.pkg.build_backend_plugin import PyInstallerBackend


class _Args:
    def __init__(self, console=False):
        self.console = console


@pytest.fixture
def patched(monkeypatch, tmp_path):
    calls = {"backend": 0, "installer": 0}
    settings = object()

    monkeypatch.setattr(build_cmd, "find_project_root", lambda: tmp_path)
    monkeypatch.setattr(build_cmd, "load_settings", lambda root: settings)
    monkeypatch.setattr(
        PyInstallerBackend, "build",
        lambda self, root, s, c: (calls.__setitem__("backend", 1), 0)[1],
    )
    monkeypatch.setattr(build_cmd, "create_installer", lambda root, s: (calls.__setitem__("installer", 1), tmp_path / "app.exe")[1])
    return calls


def test_normal_build_calls_installer(patched):
    rc = build_cmd.run(_Args(console=False))
    assert rc == 0
    assert patched["backend"] == 1
    assert patched["installer"] == 1


def test_console_build_skips_installer(patched):
    rc = build_cmd.run(_Args(console=True))
    assert rc == 0
    assert patched["backend"] == 1
    assert patched["installer"] == 0


def test_backend_failure_skips_installer(monkeypatch, patched):
    monkeypatch.setattr(PyInstallerBackend, "build", lambda self, root, s, c: 5)
    rc = build_cmd.run(_Args(console=False))
    assert rc == 5
    assert patched["installer"] == 0
