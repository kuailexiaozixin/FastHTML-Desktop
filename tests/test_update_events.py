"""0.2.110/0.2.111 — update lifecycle events: the full progress/cancel/complete stream.
0.2.130 adds download.installed — the install-ready handoff after completed.

Before 0.2.110 the updater's progress callback existed but cancel was
invisible: applicationUpdate.cancel returned nothing and the JS side had no
way to know a cancel actually took effect. 0.2.110 wired progress/cancelled
through an on_event sink; 0.2.111 completes the stream with a download.completed
terminal so a JS listener sees the whole lifecycle without polling.
Cancel remains terminal (code -2, "取消更新"), and the .part partial is
still KEPT for the next attempt's Range resume (0.2.103) — a cancel is a
STOP, not a DELETE.

Each test is a mutation check: revert the on_event wiring and this file
goes red.
"""
from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest

import fasthtml_desktop.update.application_update as au
from fasthtml_desktop.update.application_update import ApplicationUpdater


class _Resp:
    """A fake streamed response usable as `with client.stream(...) as r`.

    `cancel_at_chunk` (1-based): when iter_bytes reaches that chunk, it
    invokes the updater's cancel() (emitting download.cancelled + setting
    the flag) and then stops yielding, simulating a user pressing cancel
    mid-download. The REAL _download sees the raised _DownloadCancelled
    and returns its terminal cancel result — exactly as on a real network.
    """

    def __init__(self, payload, cancel_at_chunk=None, updater=None):
        self._p = payload
        self._cancel_at = cancel_at_chunk
        self._updater = updater
        self.headers = {"Content-Length": str(len(payload))}
        self.status_code = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        return None

    def iter_bytes(self, chunk_size=65536):
        for index in range(0, len(self._p), chunk_size):
            if self._cancel_at is not None and (index // chunk_size) + 1 >= self._cancel_at:
                self._updater.cancel()
                raise au._DownloadCancelled()
            yield self._p[index:index + chunk_size]


def _updater(tmp_path, monkeypatch, events=None, cancel_at_chunk=None,
              total=64 * 1024 * 4):
    payload = b"X" * total
    s = SimpleNamespace()
    s.download_dir = tmp_path / "dl"
    s.project = SimpleNamespace(name="A", version="1.0", slug="a")
    s.application_update = SimpleNamespace(enabled=True, release_url="https://x",
                                           channel="", public_key="",
                                           check_interval_seconds=0,
                                           check_on_startup=False)

    events = events if events is not None else []

    def _on_event(event, payload):
        events.append((event, payload))

    updater = ApplicationUpdater(s, progress=lambda _p: None, on_event=_on_event)

    def _fake_client_factory(**kw):
        class _Client:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def stream(self, method, url, timeout=None, headers=None):
                return _Resp(payload, cancel_at_chunk=cancel_at_chunk,
                            updater=updater)
        return _Client()

    monkeypatch.setattr(au.httpx, "Client", _fake_client_factory)

    digest = "sha256:" + hashlib.sha256(payload).hexdigest()
    asset = {"name": "app-windows.exe",
             "browser_download_url": "https://x/a",
             "digest": digest, "size": total}
    updater.check = lambda: {"code": 0, "msg": "有新版", "channel": "stable",
                              "htmlUrl": "", "body": "", "assets": [asset]}
    return updater, events, payload


# --- progress flows as download.progress events -------------------------------------------

def test_progress_emits_download_progress_events(tmp_path, monkeypatch):
    updater, events, _ = _updater(tmp_path, monkeypatch=monkeypatch)
    result = updater.download()
    assert result["code"] == 0, result
    progress_payloads = [p for e, p in events if e == "download.progress"]
    assert progress_payloads, "every progress callback must also emit an event"
    assert progress_payloads[-1]["percentage"] == 100, progress_payloads[-1]


def test_progress_event_payload_keeps_numeric_fields(tmp_path, monkeypatch):
    updater, events, _ = _updater(tmp_path, monkeypatch=monkeypatch)
    updater.download()
    progress_payloads = [p for e, p in events if e == "download.progress"]
    assert progress_payloads, events
    payload = progress_payloads[-1]
    assert "downloaded" in payload and "total" in payload, payload
    assert payload["total"] == payload["downloaded"] == 4 * 64 * 1024, payload


def test_success_emits_download_completed_with_the_path(tmp_path, monkeypatch):
    """0.2.111: a landed download reports its third terminal — completed."""
    updater, events, _ = _updater(tmp_path, monkeypatch=monkeypatch)
    result = updater.download()
    assert result["code"] == 0, result
    completed = [p for e, p in events if e == "download.completed"]
    assert completed, events
    assert completed[0]["downloadPath"] == result["downloadPath"], completed
    assert completed[0]["name"] == "app-windows.exe", completed


def test_completed_is_followed_by_installed_as_the_final_terminal(tmp_path, monkeypatch):
    """0.2.130: progress -> completed -> installed, exactly one each, installed last."""
    updater, events, _ = _updater(tmp_path, monkeypatch=monkeypatch)
    updater.download()
    names = [e for e, _ in events]
    assert names[-1] == "download.installed", names
    assert names.count("download.installed") == 1, names
    assert names.count("download.completed") == 1, names
    assert names.index("download.progress") < names.index("download.completed"), names
    assert names.index("download.completed") < names.index("download.installed"), names


def test_success_emits_download_installed_with_the_manifest(tmp_path, monkeypatch):
    """0.2.130: the install-ready handoff carries the full check manifest."""
    updater, events, _ = _updater(tmp_path, monkeypatch=monkeypatch)
    result = updater.download()
    assert result["code"] == 0, result
    installed = [p for e, p in events if e == "download.installed"]
    assert installed, events
    payload = installed[0]
    assert payload["downloadPath"] == result["downloadPath"], payload
    assert payload["name"] == "app-windows.exe", payload
    assert payload["manifest"]["code"] == 0, payload
    assert payload["manifest"]["assets"][0]["name"] == "app-windows.exe", payload


def test_cancelled_download_emits_no_completed(tmp_path, monkeypatch):
    """A cancel must not also report completion (exactly one terminal)."""
    updater, events, _ = _updater(tmp_path, cancel_at_chunk=3,
                                  monkeypatch=monkeypatch)
    result = updater.download()
    assert result["code"] == -2, result
    assert not any(e == "download.completed" for e, _ in events), events


def test_cancelled_download_emits_no_installed(tmp_path, monkeypatch):
    """0.2.130: nothing is install-ready after a cancel — no installed event."""
    updater, events, _ = _updater(tmp_path, cancel_at_chunk=3,
                                  monkeypatch=monkeypatch)
    result = updater.download()
    assert result["code"] == -2, result
    assert not any(e == "download.installed" for e, _ in events), events


# --- cancel is reported and stops the download -------------------------------------------

def test_cancel_mid_download_emits_download_cancelled(tmp_path, monkeypatch):
    updater, events, _ = _updater(tmp_path, cancel_at_chunk=3,
                                  monkeypatch=monkeypatch)
    result = updater.download()
    assert result["code"] == -2 and "取消" in result["msg"], result
    assert any(e == "download.cancelled" for e, _ in events), events


def test_cancelled_download_keeps_the_partial_for_resume(tmp_path, monkeypatch):
    """Cancel must NOT delete the .part (0.2.103 resume depends on it)."""
    updater, events, _ = _updater(tmp_path, cancel_at_chunk=3,
                                  monkeypatch=monkeypatch)
    updater.download()
    part = list((tmp_path / "dl").glob("*.part"))
    assert part, "a cancelled download must keep its partial for the next resume"
    assert part[0].stat().st_size > 0


def test_cancel_event_payload_names_the_reason(tmp_path, monkeypatch):
    updater, events, _ = _updater(tmp_path, cancel_at_chunk=3,
                                 monkeypatch=monkeypatch)
    updater.download()
    cancel_payload = next(p for e, p in events if e == "download.cancelled")
    assert cancel_payload.get("reason") == "user", cancel_payload


# --- the sink is optional and failure-safe ------------------------------------------------

def test_updater_without_on_event_runs_silently(tmp_path):
    """Historical construction (no on_event) must not raise or emit anything."""
    payload = b"Y" * (64 * 1024)
    s = SimpleNamespace()
    s.download_dir = tmp_path / "dl"
    s.project = SimpleNamespace(name="A", version="1.0", slug="a")
    s.application_update = SimpleNamespace(enabled=True, release_url="https://x",
                                           channel="", public_key="")

    class _Resp:
        def __init__(self, payload):
            self._p = payload
            self.headers = {"Content-Length": str(len(payload))}
            self.status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            return None

        def iter_bytes(self, chunk_size=65536):
            for i in range(0, len(self._p), chunk_size):
                yield self._p[i:i + chunk_size]

    class _Client:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def stream(self, method, url, timeout=None, headers=None):
            return _Resp(payload)

    updater = ApplicationUpdater(s)   # no on_event at all
    au.httpx.Client = lambda **kw: _Client()   # real _download runs
    updater.check = lambda: {
        "code": 0, "msg": "有新版", "htmlUrl": "", "body": "",
        "assets": [{"name": "app-windows.exe",
                    "browser_download_url": "https://x/a",
                    "digest": "sha256:" + hashlib.sha256(payload).hexdigest(),
                    "size": len(payload)}]}
    result = updater.download()
    assert result["code"] == 0, result   # and nothing was emitted


def test_event_sink_failure_does_not_break_the_download(tmp_path, monkeypatch):
    """A throwing sink is swallowed: the download itself still succeeds."""
    updater, _events, _ = _updater(tmp_path, monkeypatch=monkeypatch)
    events = []

    def _exploding(event, payload):
        events.append(event)
        raise RuntimeError("sink on fire")

    updater._on_event = _exploding
    result = updater.download()
    assert result["code"] == 0, result
    assert events, "the sink WAS called (progress events flow through it)"
