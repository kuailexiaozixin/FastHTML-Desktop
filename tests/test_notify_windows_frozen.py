"""0.2.136 — frozen-app honesty for the Windows toast path.

pywebview runs inside PyInstaller, where the WinRT ToastNotificationManager
path this plugin uses on Windows can register nothing (no AppUserModelId /
shortcut pin), so the PowerShell call can raise or return non-zero.

Before this, a Windows send in a frozen build reported ``{"sent": true}``
based only on the subprocess not raising — the exact silent no-op this
plugin exists to refuse. The fix is a verifiable capability probe plus a
frozen-app detection that summarises what must be added, and only then a
honest ``sent: true``.
"""
from __future__ import annotations

import platform
import subprocess

import pytest

import fasthtml_desktop.plugins.notification_plugin as np_mod
from fasthtml_desktop.bridge import BridgeError
from fasthtml_desktop.plugins.notification_plugin import (
    NotificationPlugin,
    _render_command,
)
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Nf"\nslug="nft"\nversion="1.0.0"\n'
        'identifier="com.x.nft"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    s.app_data_dir.mkdir(parents=True, exist_ok=True)
    return s


@pytest.fixture
def app(settings):
    a_app = NotificationPlugin()
    a_app.setup(type("App", (), {"window": object()})())
    return a_app


def _windows(monkeypatch):
    monkeypatch.setattr(np_mod, "_find", lambda exe: exe == "powershell.exe")
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setattr(np_mod, "_probe_windows_toast", lambda: True)
    monkeypatch.setattr(np_mod, "_is_frozen", lambda: True)


@pytest.mark.parametrize("returncode", [0, 1])
def test_frozen_windows_failure_is_not_reported_as_sent(app, monkeypatch, returncode):
    """A frozen Windows send that fails must RAISE a diagnosable failure,
    not return `{"sent": true}`."""
    _windows(monkeypatch)
    monkeypatch.setattr(
        np_mod.subprocess, "run",
        lambda argv, **kw: type("R", (), {
            "returncode": returncode,
            "stdout": b"",
            "stderr": b"The group or resource is not in the correct state.",
        })(),
    )
    if returncode == 0:
        assert app._send(title="Done", body="x") == {
            "sent": True, "backend": "windows-toast", "action": None}
        return
    with pytest.raises(BridgeError) as exc:
        app._send(title="Done", body="x")
    assert exc.value.code == "NOTIFY_FAILED", exc.value
    assert "appUserModelID" in str(exc.value), str(exc.value)
    assert "冻结应用中的 Windows 通知发送失败" in str(exc.value), str(exc.value)


def test_frozen_windows_timeout_is_not_reported_as_sent(app, monkeypatch):
    _windows(monkeypatch)

    def _boom(*_a, **_kw):
        raise subprocess.TimeoutExpired(cmd=["powershell.exe"], timeout=15)

    monkeypatch.setattr(np_mod.subprocess, "run", _boom)
    with pytest.raises(BridgeError) as exc:
        app._send(title="Done", body="x")
    assert exc.value.code == "NOTIFY_FAILED", exc.value
    assert "appUserModelID" in str(exc.value), str(exc.value)


def test_frozen_windows_without_probe_fails_diagnosably(app, monkeypatch):
    """No verified toast runtime: the send must not reach a subprocess at all."""
    _windows(monkeypatch)
    monkeypatch.setattr(np_mod, "_probe_windows_toast", lambda: False)
    called = []
    monkeypatch.setattr(
        np_mod.subprocess, "run",
        lambda argv, **kw: called.append(argv) or type("R", (), {
            "returncode": 0, "stdout": b"", "stderr": b""})(),
    )
    with pytest.raises(BridgeError) as exc:
        app._send(title="Done", body="x")
    assert called == [], "an unverified frozen toast runtime must not run powershell"
    assert "NOTIFY_WINDOWS_FROZEN_UNVERIFIED" == exc.value.code, exc.value
    assert "appUserModelID" in str(exc.value), str(exc.value)


def test_probe_timeout_is_false_not_an_error(app, monkeypatch):
    monkeypatch.setattr(np_mod, "_find", lambda exe: exe == "powershell.exe")
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setattr(np_mod, "_is_frozen", lambda: True)

    def _boom(*_a, **_kw):
        raise subprocess.TimeoutExpired(cmd=["powershell.exe"], timeout=15)

    monkeypatch.setattr(np_mod.subprocess, "run", _boom)
    assert app._probe_windows_toast() is False


def test_windows_toast_uses_the_aumid_not_the_title():
    script = _render_command(
        "windows-toast", title="Done", body="x", aumid="com.x.app")[-1]
    assert "CreateToastNotifier('com.x.app')" in script, script
    assert "CreateToastNotifier('Done')" not in script, script
    assert "ToastText02" in script and "Done" in script, script


def test_aumid_prefers_settings_app_id_then_app_name():
    plugin = NotificationPlugin()
    plugin.setup(type("App", (), {
        "name": "fallback",
        "settings": type("S", (), {"app_id": "com.x.identity"})(),
    })())
    assert plugin._aumid() == "com.x.identity"
    plugin.setup(type("App", (), {"name": "fallback"})())
    assert plugin._aumid() == "fallback"


def test_non_frozen_windows_stays_unchanged(app, monkeypatch):
    """Development mode keeps the historical one-shot PowerShell contract."""
    monkeypatch.setattr(np_mod, "_find", lambda exe: exe == "powershell.exe")
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setattr(np_mod, "_is_frozen", lambda: False)
    monkeypatch.setattr(np_mod, "_probe_windows_toast", lambda: False)
    seen = {}

    def _ok(argv, **kw):
        seen.update(argv=argv)
        return type("R", (), {"returncode": 0, "stdout": b"", "stderr": b""})()

    monkeypatch.setattr(np_mod.subprocess, "run", _ok)
    res = app._send(title="x", body="y")
    assert res == {"sent": True, "backend": "windows-toast", "action": None}, res
    assert "ToastText02" in seen["argv"][-1], seen