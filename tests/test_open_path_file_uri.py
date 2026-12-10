"""0.2.17 — open_path must decode file:// URIs to a real local path.

0.2.0's hardening stripped the scheme with a bare
`path[len("file://"):]`, which turns the canonical form
`file:///C:/Temp/x` into `/C:/Temp/x` and — on Windows — into
`\\C:\\Temp\\x` after Path normalisation: a broken path that is neither
absolute nor relative, so os.startfile("系统找不到指定的路径") always fails.
The canonical three-slash form IS the correct URI for a Windows absolute
path, so rejecting it is a real regression.

0.2.17 decodes file:// URIs with urlsplit().path + unquote + url2pathname:
  - file:///C:/Temp/x      -> C:\\Temp\\x   (Windows drive)
  - file:///tmp/a          -> /tmp/a        (POSIX)
  - file:///C:/Program%20Files/a b.exe -> C:\\Program Files\\a b.exe

The Windows metachar allow-list also had to move from the raw input to the
resolved local path: a percent-encoded URI contains `%`, which is not a shell
metachar — it is URI encoding. Checking the raw path rejected the legal
`file:///C:/Program%20Files/x`.

Each test is a mutation check: revert the 0.2.17 fix in services/system.py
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
        '[project]\nname="Uri"\nslug="uri"\nversion="1.0.0"\n'
        'identifier="com.x.uri"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakePlatform:
    def __init__(self, name):
        self._name = name

    def system(self):
        return self._name


def _capture_open(monkeypatch):
    """Capture what open_path actually hands to os.startfile / subprocess.call."""
    import fasthtml_desktop.services.system as sysmod
    captured = {}
    monkeypatch.setattr(sysmod, "platform", _FakePlatform("Windows"))

    def _startfile(target):
        captured["target"] = target
    monkeypatch.setattr(sysmod.os, "startfile", _startfile, raising=False)

    def _call(cmd):
        captured["cmd"] = cmd
        return 0
    monkeypatch.setattr(sysmod.subprocess, "call", _call, raising=False)
    return captured


# --- the core regression: canonical file:/// drive URIs -----------------------

def test_file_uri_drive_form_resolves_to_drive_path(settings, monkeypatch):
    """file:///C:/Temp/x must resolve to C:\\Temp\\x, NOT \\C:\\Temp\\x."""
    captured = _capture_open(monkeypatch)
    SystemService(settings, lambda: None).open_path("file:///C:/Temp/x")
    assert captured["target"] == r"C:\Temp\x", captured.get("target")


def test_file_uri_percent_encoded_space(settings, monkeypatch):
    """A percent-encoded space must decode and NOT be rejected as a metachar."""
    captured = _capture_open(monkeypatch)
    SystemService(settings, lambda: None).open_path("file:///C:/Program%20Files/a.exe")
    assert captured["target"] == r"C:\Program Files\a.exe", captured.get("target")


def test_file_uri_nested_encoded_space(settings, monkeypatch):
    captured = _capture_open(monkeypatch)
    SystemService(settings, lambda: None).open_path("file:///C:/Program%20Files/a%20b.exe")
    assert captured["target"] == r"C:\Program Files\a b.exe", captured.get("target")


def test_plain_drive_path_unchanged(settings, monkeypatch):
    """A plain C:\\... path keeps working byte-identically (regression)."""
    captured = _capture_open(monkeypatch)
    SystemService(settings, lambda: None).open_path(r"C:\Temp\x")
    assert captured["target"] == r"C:\Temp\x", captured.get("target")


def test_metachars_still_rejected_in_plain_path(settings, monkeypatch):
    """The 0.2.0 shell-metachar guard must still reject a plain path (regression)."""
    import fasthtml_desktop.services.system as sysmod
    monkeypatch.setattr(sysmod, "platform", _FakePlatform("Windows"))
    with pytest.raises(BridgeError, match="shell 元字符"):
        SystemService(settings, lambda: None).open_path(r"C:\x & del /f /q y")


def test_file_uri_absolute_dotdot_collapses_within_drive(settings, monkeypatch):
    """An absolute URI with '..' normalises INSIDE the drive — it cannot escape it.

    A drive-absolute path has nothing to escape to, so normpath folds the
    '..' away; the guard rightly stays silent and the result must contain no
    '..' component at all. (A RELATIVE '../x' still gets rejected — that is
    the 0.2.0 case, covered in tests/test_security_open_path.py.)
    """
    captured = _capture_open(monkeypatch)
    SystemService(settings, lambda: None).open_path("file:///C:/Temp/../../evil")
    assert captured["target"] == r"C:\evil", captured.get("target")
    assert ".." not in captured["target"], captured.get("target")


def test_unsafe_uri_scheme_still_rejected(settings, monkeypatch):
    """javascript:/data: URIs are still rejected (regression from 0.2.0)."""
    captured = _capture_open(monkeypatch)
    with pytest.raises(BridgeError):
        SystemService(settings, lambda: None).open_path("javascript:alert(1)")
    assert "target" not in captured


def test_file_uri_on_posix(settings, tmp_path, monkeypatch):
    """On POSIX, file:///tmp/a resolves to /tmp/a — url2pathname is a no-op there.

    Uses Path.as_uri() so the URI is in its canonical form; the 0.2.0-era
    hand-built `f"file://{windows_path}"` is a malformed URI (backslashes) that
    only worked by accident under the old bare prefix strip.
    """
    import fasthtml_desktop.services.system as sysmod
    monkeypatch.setattr(sysmod, "platform", _FakePlatform("Linux"))
    captured = {}
    monkeypatch.setattr(
        sysmod.subprocess, "call",
        lambda cmd: captured.update(cmd=cmd) or 0, raising=False)
    target = tmp_path / "a.txt"
    target.write_text("x", encoding="utf-8")
    uri = target.as_uri()
    assert SystemService(settings, lambda: None).open_path(uri) is True
    assert captured["cmd"] == ["xdg-open", str(target)], captured.get("cmd")