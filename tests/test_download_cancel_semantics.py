"""0.2.29 — a cancelled download is a terminal state, not a retryable failure.

Before 0.2.29, _download_release's retry loop treated a cancellation as a
failure: `_download` returns {"status": False, "msg": "取消更新" when the user
pressed cancel mid-stream, and the loop's `result["msg"] != "连接超时"` branch
returned "下载程序包失败: 取消更新" — the user was told the download FAILED
instead of respecting the cancellation. cancel()'s contract (since 0.2.1) is
"cancel = stop", so a cancelled download must end the retry loop immediately
and report "取消更新".

0.2.29 returns the cancellation result verbatim and breaks out of the retry
loop; only "连接超时" is retried.

Each test is a mutation check: revert the 0.2.29 fix in
update/application_update.py and this file goes red.
"""
from __future__ import annotations

import types

import pytest

from fasthtml_desktop.update import application_update as au
from fasthtml_desktop.update.application_update import ApplicationUpdater


@pytest.fixture
def updater(tmp_path, monkeypatch):
    s = types.SimpleNamespace()
    s.download_dir = tmp_path / "downloads"
    s.project = types.SimpleNamespace(name="App", version="1.0.0", slug="app")
    s.application_update = types.SimpleNamespace(
        enabled=True, release_url="https://api.github.com/repos/o/r/releases/latest")
    return ApplicationUpdater(s, lambda _v: None)


def test_cancelled_download_is_not_retried(updater, monkeypatch):
    """A cancellation must end the loop immediately — no retry, no failure."""
    calls = {"n": 0}

    def _cancel_after_first(url, path, size, digest=""):
        calls["n"] += 1
        return {"status": False, "msg": "取消更新"}
    monkeypatch.setattr(updater, "_download", _cancel_after_first)
    monkeypatch.setattr(updater, "check", lambda: {"code": 0, "assets": [
        {"name": "App.exe", "size": 10,
         "digest": "sha256:" + "0" * 64,
         "browser_download_url": "https://x/a.exe"},
    ]})
    monkeypatch.setattr(updater, "select_asset", lambda a: a[0])

    out = updater.download()
    assert out == {"code": -2, "msg": "取消更新"}, out
    assert calls["n"] == 1, f"a cancelled download must not be retried, got {calls['n']}"


def test_timeout_still_retried(updater, monkeypatch):
    """A timeout is still retried (the 0.2.0 behaviour must not regress)."""
    calls = {"n": 0}

    def _timeout(url, path, size, digest=""):
        calls["n"] += 1
        return {"status": False, "msg": "连接超时"}
    monkeypatch.setattr(updater, "_download", _timeout)
    monkeypatch.setattr(updater, "check", lambda: {"code": 0, "assets": [
        {"name": "App.exe", "size": 10,
         "digest": "sha256:" + "0" * 64,
         "browser_download_url": "https://x/a.exe"},
    ]})
    monkeypatch.setattr(updater, "select_asset", lambda a: a[0])

    out = updater.download()
    assert out["msg"] == "下载程序包失败: 连接超时", out
    assert calls["n"] == 3, f"a timeout must still retry 3 times, got {calls['n']}"


def test_cancel_before_download_is_cleared_by_download(updater, monkeypatch):
    """0.2.1 semantics: download() clears a pre-set cancel at entry.

    A cancel() from a PREVIOUS session must not poison the next download —
    that is exactly the 0.2.1 cancel-flag-leak fix. So a cancel set before
    download() is intentionally cleared and the download proceeds.
    """
    calls = {"n": 0}

    def _ok(url, path, size, digest=""):
        calls["n"] += 1
        return {"status": True, "msg": "下载成功", "downloadPath": str(path)}
    monkeypatch.setattr(updater, "_download", _ok)
    monkeypatch.setattr(updater, "check", lambda: {"code": 0, "assets": [
        {"name": "App.exe", "size": 10,
         "digest": "sha256:" + "0" * 64,
         "browser_download_url": "https://x/a.exe"},
    ]})
    monkeypatch.setattr(updater, "select_asset", lambda a: a[0])
    updater.cancel()          # set BEFORE download
    out = updater.download()  # download() clears it at entry (0.2.1)
    assert out["code"] == 0, out
    assert calls["n"] == 1, calls


def test_success_after_timeout_retry(updater, monkeypatch):
    """Two timeouts then success still succeeds (regression for the retry path)."""
    calls = {"n": 0}

    def _flaky(url, path, size, digest=""):
        calls["n"] += 1
        if calls["n"] < 3:
            return {"status": False, "msg": "连接超时"}
        return {"status": True, "msg": "下载成功", "downloadPath": str(path)}
    monkeypatch.setattr(updater, "_download", _flaky)
    monkeypatch.setattr(updater, "check", lambda: {"code": 0, "assets": [
        {"name": "App.exe", "size": 10,
         "digest": "sha256:" + "0" * 64,
         "browser_download_url": "https://x/a.exe"},
    ]})
    monkeypatch.setattr(updater, "select_asset", lambda a: a[0])

    out = updater.download()
    assert out["code"] == 0, out
    assert calls["n"] == 3, calls