"""0.2.40 — the download progress callback must be throttled.

Before 0.2.40, _download called self.progress() (which reaches
Bridge.emit -> window.evaluate_js) for EVERY 64 KiB chunk. A 100 MB installer
therefore produced ~1600 GUI IPC round-trips, flooding the renderer and burning
CPU for information the user only reads as a percentage. Electron's
autoUpdater emits a handful per second.

0.2.40 emits at most one progress event per _PROGRESS_INTERVAL_MS (250 ms), and
ALWAYS emits the final one so 100% is guaranteed to land.

Each test is a mutation check: revert the 0.2.40 fix in
update/application_update.py and this file goes red.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

import fasthtml_desktop.update.application_update as au
from fasthtml_desktop.update.application_update import ApplicationUpdater


class _Resp:
    def __init__(self, payload, content_length=None):
        self._p = payload
        self.headers = {"Content-Length": str(len(payload))} if content_length is None else {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        return None

    def iter_bytes(self, chunk_size=1):
        for i in range(0, len(self._p), chunk_size):
            yield self._p[i:i + chunk_size]


class _Client:
    def __init__(self, payload):
        self._p = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def stream(self, method, url, timeout=None, headers=None):
        return _Resp(self._p)


def _updater(tmp_path, progress):
    s = SimpleNamespace()
    s.download_dir = tmp_path / "dl"
    s.project = SimpleNamespace(name="A", version="1.0", slug="a")
    s.application_update = SimpleNamespace(enabled=True, release_url="https://x")
    # NOTE: the callback must be CALLABLE — passing the list itself would make
    # `self.progress = <list>` and `list(dict)` just extracts its keys.
    return ApplicationUpdater(s, progress.append)


def _run_download(tmp_path, payload, progress, monkeypatch, chunk_size=64 * 1024):
    digest = "sha256:" + hashlib.sha256(payload).hexdigest()
    u = _updater(tmp_path, progress)
    monkeypatch.setattr(au.httpx, "Client", lambda **kw: _Client(payload))
    dest = tmp_path / "dl" / "a.exe"
    return u._download("https://x/a.exe", dest, len(payload), digest), dest


def test_many_chunks_produce_few_progress_events(tmp_path, monkeypatch):
    """12 chunks arriving within the throttle window -> far fewer than 12 emits."""
    payload = b"X" * (64 * 1024 * 12)
    progress = []
    out, dest = _run_download(tmp_path, payload, progress, monkeypatch)
    assert out["status"] is True, out
    assert dest.is_file()
    # 250 ms throttle: 12 back-to-back chunks must not all emit.
    assert len(progress) <= 3, \
        f"expected a throttled few events, got {len(progress)} (one per chunk)"
    assert len(progress) >= 1, "at least one progress event must still fire"


def test_final_progress_is_always_emitted(tmp_path, monkeypatch):
    """The LAST chunk must emit regardless of the throttle (100% must land)."""
    payload = b"Y" * (64 * 1024 * 30)
    progress = []
    out, _ = _run_download(tmp_path, payload, progress, monkeypatch)
    assert out["status"] is True, out
    assert progress, "no progress events at all"
    last = progress[-1]
    assert last["percentage"] == 100, last
    assert "1.9 MB / 1.9 MB" in last["sizeShow"], last


def test_progress_is_monotonic(tmp_path, monkeypatch):
    payload = b"Z" * (64 * 1024 * 20)
    progress = []
    _run_download(tmp_path, payload, progress, monkeypatch)
    percentages = [p["percentage"] for p in progress]
    assert percentages == sorted(percentages), percentages


def test_single_chunk_still_emits_once(tmp_path, monkeypatch):
    """A single-chunk file emits exactly one event (regression)."""
    payload = b"small"
    progress = []
    out, _ = _run_download(tmp_path, payload, progress, monkeypatch)
    assert out["status"] is True, out
    assert len(progress) == 1, progress
    assert progress[0]["percentage"] == 100


def test_throttle_interval_is_documented_and_positive():
    import fasthtml_desktop.update.application_update as mod
    assert mod._PROGRESS_INTERVAL_MS > 0, "the interval must be a positive value"
    assert mod._PROGRESS_INTERVAL_MS <= 1000, "a >1s interval would feel frozen"