"""Prove-It: build.py's control flow was changed to wire create_installer.
Verify console mode skips installer, normal mode calls it, and PyInstaller
failure short-circuits. All subprocess calls mocked (no real packaging).
"""
import pytest

from fasthtml_desktop.commands import build as build_cmd


class _Args:
    def __init__(self, console=False):
        self.console = console


@pytest.fixture
def patched(monkeypatch, tmp_path):
    calls = {"spec": 0, "pyinstaller": 0, "installer": 0}
    settings = object()

    monkeypatch.setattr(build_cmd, "find_project_root", lambda: tmp_path)
    monkeypatch.setattr(build_cmd, "load_settings", lambda root: settings)
    monkeypatch.setattr(build_cmd, "create_spec", lambda root, s, c: (calls.__setitem__("spec", 1), tmp_path / "x.spec")[1])
    monkeypatch.setattr(build_cmd.subprocess, "call", lambda cmd, cwd: (calls.__setitem__("pyinstaller", 1), 0)[1])
    monkeypatch.setattr(build_cmd, "create_installer", lambda root, s: (calls.__setitem__("installer", 1), tmp_path / "app.exe")[1])
    return calls


def test_normal_build_calls_installer(patched):
    rc = build_cmd.run(_Args(console=False))
    assert rc == 0
    assert patched["pyinstaller"] == 1
    assert patched["installer"] == 1


def test_console_build_skips_installer(patched):
    rc = build_cmd.run(_Args(console=True))
    assert rc == 0
    assert patched["pyinstaller"] == 1
    assert patched["installer"] == 0


def test_pyinstaller_failure_skips_installer(monkeypatch, patched):
    monkeypatch.setattr(build_cmd.subprocess, "call", lambda cmd, cwd: 5)
    rc = build_cmd.run(_Args(console=False))
    assert rc == 5
    assert patched["installer"] == 0
