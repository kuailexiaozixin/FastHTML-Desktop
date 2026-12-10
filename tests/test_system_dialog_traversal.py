"""0.2.10 — SystemService file-dialog directory traversal guard.

0.2.0 hardened open_path against ".." traversal, but the three dialog
methods (open_file_dialog / save_file_dialog / select_directory) forwarded
their `directory` parameter verbatim to webview.create_file_dialog. On
Windows a directory containing ".." could point the native dialog outside
the app's intended sandbox; on some backends a non-existent directory is
silently replaced by the cwd, hiding the bug. 0.2.10 adds a ".." guard
consistent with open_path's 0.2.0 contract.

Each test is a mutation check: revert the 0.2.10 fix in services/system.py
and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.bridge import BridgeError
from fasthtml_desktop.services import SystemService
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Dlg"\nslug="dlg"\nversion="1.0.0"\n'
        'identifier="com.x.dlg"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakeWindow:
    """Duck-typed pywebview window that records every create_file_dialog call."""
    def __init__(self, result=()):
        self._result = result
        self.calls: list[dict] = []

    def create_file_dialog(self, **kwargs):
        self.calls.append(kwargs)
        return self._result


@pytest.fixture
def sys_with_window(settings):
    """SystemService with a fake window so dialog methods run without a GUI."""
    window = _FakeWindow(result=("/tmp/picked.png",))
    return SystemService(settings, lambda: window), window


def test_open_file_dialog_rejects_traversal_directory(sys_with_window):
    svc, window = sys_with_window
    with pytest.raises(BridgeError, match="路径穿越|traversal"):
        svc.open_file_dialog(directory="../outside")
    assert not window.calls, "dialog must not be invoked for a traversal directory"


def test_save_file_dialog_rejects_traversal_directory(sys_with_window):
    svc, window = sys_with_window
    with pytest.raises(BridgeError, match="路径穿越|traversal"):
        svc.save_file_dialog(directory="../../evil")
    assert not window.calls


def test_select_directory_rejects_traversal_directory(sys_with_window):
    svc, window = sys_with_window
    with pytest.raises(BridgeError, match="路径穿越|traversal"):
        svc.select_directory(directory="../sneaky")
    assert not window.calls


def test_legal_directory_still_works(sys_with_window):
    """A normal directory (no ..) keeps working — regression guard."""
    svc, window = sys_with_window
    result = svc.open_file_dialog(directory="/tmp")
    assert result, "legal directory must produce a result"
    assert window.calls and window.calls[0]["directory"] == "/tmp"


def test_empty_directory_still_works(sys_with_window):
    """An empty directory means 'let the OS decide' and must stay legal."""
    svc, window = sys_with_window
    result = svc.select_directory(directory="")
    assert result is not None
    assert window.calls[0]["directory"] == ""
