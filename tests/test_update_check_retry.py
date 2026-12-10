"""0.2.27 — the update check retries once on a transient transport failure.

Before 0.2.27, ApplicationUpdater.check() issued exactly ONE request. A single
transient network failure therefore failed the whole update check and the user
had to retry manually — while Electron's autoUpdater retries transient
failures. (_download already had a 3-attempt retry; the check path had none.)

0.2.27 marks the _get_release failure mode: transport errors are
`retryable=True` (one immediate retry after _CHECK_RETRY_DELAY_S), while
deterministic failures — a non-http scheme or a malformed release payload —
are `retryable=False` (retrying cannot help, so it must not delay the error).

Each test is a mutation check: revert the 0.2.27 fix in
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
    # Keep the retry instantaneous.
    monkeypatch.setattr(au.time, "sleep", lambda *_: None)
    return ApplicationUpdater(s, lambda _v: None)


def _release(**kw):
    base = {"tag_name": "2.0.0", "assets": [], "body": ""}
    base.update(kw)
    return base


class _Resp:
    def __init__(self, payload):
        self._payload = payload
    def raise_for_status(self):
        return None
    def json(self):
        return self._payload


def test_transient_failure_is_retried_and_succeeds(updater, monkeypatch):
    """A first transport failure followed by a good response -> success."""
    calls = {"n": 0}
    def _flaky(url, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise au.httpx.ConnectError("connection reset (simulated)")
        return _Resp(_release())
    monkeypatch.setattr(au.httpx, "get", _flaky)
    out = updater.check()
    assert out["code"] == 0 and "2.0.0" in out["msg"], out
    assert calls["n"] == 2, f"expected exactly one retry, got {calls['n']}"


def test_transient_failure_exhausted_reports_failure(updater, monkeypatch):
    """Both attempts failing -> the check still fails cleanly (no infinite retry)."""
    calls = {"n": 0}
    def _always_fail(url, **kw):
        calls["n"] += 1
        raise au.httpx.ConnectError("still down (simulated)")
    monkeypatch.setattr(au.httpx, "get", _always_fail)
    out = updater.check()
    assert out["code"] == -1 and "更新服务器检查失败" in out["msg"], out
    assert calls["n"] == 2, f"expected exactly 2 attempts, got {calls['n']}"


def test_deterministic_scheme_failure_is_not_retried(updater, monkeypatch):
    """A bad releaseUrl is deterministic — retrying cannot help."""
    calls = {"n": 0}
    def _counting(url, **kw):
        calls["n"] += 1
        return _Resp(_release())
    monkeypatch.setattr(au.httpx, "get", _counting)
    updater.settings.application_update.release_url = "ftp://host/x"
    out = updater.check()
    assert out["code"] == -1 and "releaseUrl" in out["msg"], out
    assert calls["n"] == 0, f"a deterministic failure must not retry, got {calls['n']}"


def test_malformed_response_is_not_retried(updater, monkeypatch):
    """A payload with no version field is deterministic — no retry."""
    calls = {"n": 0}
    def _counting(url, **kw):
        calls["n"] += 1
        return _Resp({"assets": []})
    monkeypatch.setattr(au.httpx, "get", _counting)
    out = updater.check()
    assert out["code"] == -1 and "版本字段" in out["msg"], out
    assert calls["n"] == 1, f"a malformed response must not retry, got {calls['n']}"


def test_healthy_check_makes_exactly_one_request(updater, monkeypatch):
    """No failure -> exactly one request (no gratuitous doubling)."""
    calls = {"n": 0}
    def _one(url, **kw):
        calls["n"] += 1
        return _Resp(_release())
    monkeypatch.setattr(au.httpx, "get", _one)
    out = updater.check()
    assert out["code"] == 0, out
    assert calls["n"] == 1, calls["n"]