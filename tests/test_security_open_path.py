"""0.2.0 security regression tests — open_path traversal/metachar hardening +
macOS bundle-id namespacing. Each assertion is a mutation check:
break the fix in services/system.py or desktop/entries.py => this goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.bridge import BridgeError
from fasthtml_desktop.desktop import entries
from fasthtml_desktop.services import SystemService
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Sec"\nslug="sec"\nversion="1.0.0"\n'
        'identifier="com.example"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def _system(settings):
    return SystemService(settings, lambda: None)


# --- open_path: path-traversal + shell-metachar hardening ----------------------

def test_open_path_rejects_traversal(settings, monkeypatch):
    """A path that normalizes to a '..' escape must be refused (pre-0.2.0 bug)."""
    import fasthtml_desktop.services.system as sysmod
    monkeypatch.setattr(sysmod, "platform", _FakePlatform("Windows"))
    with pytest.raises(BridgeError, match="目录穿越"):
        _system(settings).open_path("../evil/../../x")


def test_open_path_rejects_windows_shell_metachars(settings, monkeypatch):
    """Shell metachars in a Windows path must be refused before startfile runs."""
    import fasthtml_desktop.services.system as sysmod
    monkeypatch.setattr(sysmod, "platform", _FakePlatform("Windows"))
    # Guard: startfile must NOT be reachable on metachar input.
    startfile_called = {}
    def _no_startfile(*a, **k):
        startfile_called["hit"] = True
    monkeypatch.setattr(sysmod.os, "startfile", _no_startfile, raising=False)
    for bad in ("C:\\x & del /f /q a.txt", "C:\\x > a.txt", "C:\\x | cmd /c echo hi",
                'C:\\x "quoted"', "C:/x`", "C:/x%"):
        with pytest.raises(BridgeError, match="shell 元字符"):
            _system(settings).open_path(bad)
    assert not startfile_called.get("hit"), "startfile ran on metachar input"


def test_open_path_rejects_unsafe_uri_scheme(settings, monkeypatch):
    """Non http/https/file URI schemes (javascript: / data:) must be refused."""
    import fasthtml_desktop.services.system as sysmod
    monkeypatch.setattr(sysmod, "platform", _FakePlatform("Linux"))
    fake = {}
    def _fake_call(cmd):
        fake["cmd"] = cmd
        return 0
    monkeypatch.setattr(sysmod.subprocess, "call", _fake_call, raising=False)
    # 裸 scheme（javascript:/data:）必须被拒；ftp:// 带 "://" 也会被白名单拒。
    for bad in ("javascript:alert(1)", "data:text/html,<script>", "ftp://host/x"):
        with pytest.raises(BridgeError):
            _system(settings).open_path(bad)
    assert "cmd" not in fake, "subprocess ran on rejected scheme"


def test_open_path_http_still_allows(settings, monkeypatch):
    """http/https URLs keep working (regression guard against over-blocking)."""
    import fasthtml_desktop.services.system as sysmod
    called = {}
    def _fake_open(u):
        called["url"] = u
        return True
    monkeypatch.setattr(sysmod.webbrowser, "open", _fake_open)
    assert _system(settings).open_path("https://example.com") is True
    assert called["url"] == "https://example.com"


def test_open_path_file_url_still_allows(settings, tmp_path, monkeypatch):
    """A well-formed file:// URI to an existing file still opens (no over-block).

    Uses Path.as_uri() — the canonical URI form. The 0.2.0-era hand-built
    `f"file://{windows_path}"` is malformed (backslashes) and only worked by
    accident under the old bare prefix strip; see tests/test_open_path_file_uri.py.
    """
    import fasthtml_desktop.services.system as sysmod
    monkeypatch.setattr(sysmod, "platform", _FakePlatform("Linux"))
    target = tmp_path / "ok.txt"
    target.write_text("x", encoding="utf-8")
    fake = {}
    def _fake_call(cmd):
        fake["cmd"] = cmd
        return 0
    monkeypatch.setattr(sysmod.subprocess, "call", _fake_call)
    assert _system(settings).open_path(target.as_uri()) is True
    assert fake["cmd"] == ["xdg-open", str(target)]


# --- entries.create_entry: macOS bundle-id namespacing ------------------------

def test_macos_bundle_id_uses_identifier_namespace(tmp_path, monkeypatch):
    """CFBundleIdentifier is namespaced by the caller's identifier (0.2.0 fix)."""
    monkeypatch.setattr(entries, "platform", _FakePlatform("Darwin"))
    monkeypatch.setattr(entries, "_macos_apps_dir", lambda: tmp_path)
    p = entries.create_entry("MyApp", "/usr/bin/app", identifier="com.example")
    plist = (p / "Contents" / "Info.plist").read_text(encoding="utf-8")
    assert "com.example.myapp" in plist
    # Default (no identifier) keeps the historical namespace — backward compatible.
    p2 = entries.create_entry("MyApp2", "/usr/bin/app")
    plist2 = (p2 / "Contents" / "Info.plist").read_text(encoding="utf-8")
    assert "com.fasthtml_desktop.myapp2" in plist2


class _FakePlatform:
    """Swap in platform.system without touching the real platform module."""
    def __init__(self, name):
        self._name = name

    def system(self):
        return self._name

