"""0.2.15 — a missing/empty/non-numeric Content-Length must not abort a download.

Before 0.2.15, `_download` derived the reported total size with
`size or int(response.headers.get("Content-Length", 0))`, and the caller
`_download_release` passed `int(asset.get("size", 0))`. Both `int()` calls
raise on values that real servers and relays actually produce:

- Content-Length absent (chunked transfer) → `.get` default 0, fine;
- Content-Length present but EMPTY or non-numeric (proxy-written) → ValueError
- asset size null / non-numeric (relay-written JSON) → TypeError

Each raised into the bare `except Exception as exc` and aborted an otherwise
healthy download with an opaque message ("invalid literal for int()..."). A
relay/streamed mirror is exactly where that happens, so the update failed on
servers that DO serve the bytes.

0.2.15 adds `_as_size()` which coerces any size-ish value to a non-negative int
and yields 0 ("unknown") for None/empty/non-numeric. An unknown total degrades
to percentage 0 and "N B / 0 B" — the download still completes and the SHA-256
verification still gates integrity.

Each test is a mutation check: revert the 0.2.15 fix in
update/application_update.py and this file goes red.
"""
from __future__ import annotations

import types

import pytest

from fasthtml_desktop.update.application_update import ApplicationUpdater, _as_size


# --- 1. _as_size coercion contract -------------------------------------------

@pytest.mark.parametrize("value,expected", [
    (0, 0), (1, 1), (12345, 12345), ("12345", 12345),
    (None, 0), ("", 0), ("   ", 0), ("abc", 0), ("12.5", 0),
    (-5, 0), (-1, 0), ([], 0), ({}, 0), (object(), 0),
])
def test_as_size_coercion(value, expected):
    assert _as_size(value) == expected


# --- 2. _download survives an unparseable Content-Length ----------------------

def _updater(tmp_path):
    s = types.SimpleNamespace()
    s.download_dir = tmp_path / "downloads"
    s.project = types.SimpleNamespace(name="App", version="1.0.0", slug="app")
    s.application_update = types.SimpleNamespace(
        enabled=True, release_url="https://api.github.com/repos/o/r/releases/latest")
    return ApplicationUpdater(s, lambda _v: None)


class _FakeStreamResponse:
    """Duck-typed httpx streaming response with a controlled Content-Length."""
    def __init__(self, payload: bytes, content_length):
        self._payload = payload
        self.headers = {"Content-Length": content_length} if content_length is not None else {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def raise_for_status(self):
        return None

    def iter_bytes(self, chunk_size=1):
        for i in range(0, len(self._payload), chunk_size):
            yield self._payload[i:i + chunk_size]


class _FakeClient:
    def __init__(self, payload, content_length):
        self._payload = payload
        self._cl = content_length

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def stream(self, method, url, timeout=None, headers=None):
        return _FakeStreamResponse(self._payload, self._cl)


@pytest.mark.parametrize("content_length", ["", "   ", "not-a-number", None])
def test_download_survives_bad_content_length(tmp_path, monkeypatch, content_length):
    """An unparseable/absent Content-Length must NOT abort the download."""
    import fasthtml_desktop.update.application_update as au_mod
    import hashlib

    payload = b"A" * 2048
    digest = "sha256:" + hashlib.sha256(payload).hexdigest()
    updater = _updater(tmp_path)

    def _fake_client(*a, **kw):
        return _FakeClient(payload, content_length)
    monkeypatch.setattr(au_mod.httpx, "Client", _fake_client)

    dest = tmp_path / "downloads" / "app.exe"
    result = updater._download("https://x/a.exe", dest, 0, digest)
    assert result["status"] is True, result
    assert dest.is_file(), "the install must still land for an unknown total size"


def test_download_still_reports_progress_for_unknown_size(tmp_path, monkeypatch):
    """With size unknown, the progress callback still fires (percentage may be 0)."""
    import fasthtml_desktop.update.application_update as au_mod
    import hashlib

    payload = b"B" * 1024
    digest = "sha256:" + hashlib.sha256(payload).hexdigest()
    progress: list[dict] = []
    s = types.SimpleNamespace()
    s.download_dir = tmp_path / "downloads"
    s.project = types.SimpleNamespace(name="App", version="1.0.0", slug="app")
    s.application_update = types.SimpleNamespace(enabled=True, release_url="https://x")
    updater = ApplicationUpdater(s, lambda v: progress.append(v))

    monkeypatch.setattr(au_mod.httpx, "Client",
                        lambda *a, **kw: _FakeClient(payload, "garbage"))
    dest = tmp_path / "downloads" / "app.exe"
    result = updater._download("https://x/a.exe", dest, 0, digest)
    assert result["status"] is True, result
    assert progress, "progress callback must still fire"
    assert progress[-1]["percentage"] >= 0


def test_download_release_survives_null_asset_size(tmp_path, monkeypatch):
    """An asset with a null/non-numeric size must not TypeError the release flow."""
    updater = _updater(tmp_path)
    monkeypatch.setattr(updater, "check", lambda: {"code": 0, "assets": [
        {"name": "App_Windows.exe", "size": None, "digest": "sha256:" + "0" * 64,
         "browser_download_url": "https://x/a.exe"},
    ]})
    monkeypatch.setattr(updater, "select_asset", lambda assets: assets[0])
    captured = {}
    def _fake_download(url, path, size, digest=""):
        captured["size"] = size
        return {"status": True, "msg": "下载成功", "downloadPath": str(path)}
    monkeypatch.setattr(updater, "_download", _fake_download)
    out = updater._download_release()
    assert out["code"] == 0, out
    assert captured["size"] == 0, f"null size must coerce to 0, got {captured['size']!r}"