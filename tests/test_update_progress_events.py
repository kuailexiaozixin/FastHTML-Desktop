"""0.2.95 — download progress reaches the UI as bridge events, end to end.

The progress plumbing existed since 0.2.40 (throttled callback) and was wired
to ``bridge.emit("applicationUpdate.progress", ...)`` at Application
construction — but nothing pinned the COMPOSED path: bridge download call ->
updater -> throttled progress -> emitted events with monotonic percentages
and a guaranteed final 100. This round pins it, and enriches the payload
with raw ``downloaded`` / ``total`` byte counts (0.2.95) for JS-side math.

Each test is a mutation check: revert the 0.2.95 change and this file goes red.
"""
from __future__ import annotations

import hashlib
import platform

import pytest

import fasthtml_desktop.update.application_update as au
from fasthtml_desktop import Application
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    # download_dir derives from Path.home()/Downloads (NOT XDG) — redirect it
    # under tmp so these end-to-end downloads never touch the real profile.
    monkeypatch.setattr(Settings, "download_dir",
                        property(lambda self: tmp_path / "dl"))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="PE"\nslug="pet"\nversion="1.0.0"\n'
        'identifier="com.x.pet"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[applicationUpdate]\nreleaseUrl = "https://example.test/{channel}/latest.json"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _Resp:
    def __init__(self, payload, content_length=None, status_code=200):
        self._p = payload
        self.status_code = status_code
        self.headers = ({"Content-Length": str(len(payload))}
                        if content_length is None else {})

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
    instances: list = []

    def __init__(self, payload, content_length=None, status_code=200):
        self._p = payload
        self._cl = content_length
        self._status = status_code
        self.requests: list[dict] = []
        _Client.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def stream(self, method, url, timeout=None, headers=None):
        self.requests.append(dict(headers or {}))
        return _Resp(self._p, self._cl, self._status)


_SUFFIX = {"Windows": ".exe", "Darwin": ".dmg", "Linux": ".deb"}.get(
    platform.system(), ".exe")
# select_asset matches extension AND a platform token in the name, so the
# asset name must carry e.g. "windows" on this host (0.2.95's probe found this).
_TOKEN = {"Windows": "windows", "Darwin": "macos", "Linux": "linux"}.get(
    platform.system(), "windows")


def _asset_for(payload: bytes, size: int | None = None):
    return {
        "name": f"app-{_TOKEN}{_SUFFIX}",
        "digest": "sha256:" + hashlib.sha256(payload).hexdigest(),
        "browser_download_url": "https://example.test/app.bin",
        **({"size": size} if size is not None else {}),
    }


def _wire_download(app, monkeypatch, payload, *, with_length=True):
    """Stub release fetch + file stream; return the recorded emit list."""
    asset = _asset_for(payload, size=len(payload) if with_length else 0)

    def _fake_get_release():
        return {"status": True, "version": "v99.0.0", "htmlUrl": "",
                "assets": [asset], "body": ""}

    monkeypatch.setattr(app.application_updater, "_get_release", _fake_get_release)
    cl = len(payload) if with_length else "omit"
    monkeypatch.setattr(
        au.httpx, "Client",
        lambda **kw: _Client(payload, None if with_length else {}))
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(app.bridge, "emit",
                        lambda event, data, window=None: events.append((event, data)))
    return events


# --- end-to-end through the bridge -----------------------------------------------------------------

def test_download_emits_progress_events(settings, monkeypatch):
    payload = b"X" * (64 * 1024 * 10)
    app = Application(settings)
    events = _wire_download(app, monkeypatch, payload)

    result = app.bridge.call("applicationUpdate.download")
    assert result["ok"] and result["data"]["code"] == 0, result

    progress = [data for event, data in events
                if event == "applicationUpdate.progress"]
    assert progress, "no progress events reached the bridge"
    percentages = [p["percentage"] for p in progress]
    assert percentages == sorted(percentages), percentages
    assert progress[-1]["percentage"] == 100, progress[-1]
    # numeric fields (0.2.95): final downloaded == payload size, total known
    assert progress[-1]["downloaded"] == len(payload), progress[-1]
    assert progress[-1]["total"] == len(payload), progress[-1]
    assert all("sizeShow" in p for p in progress), progress


def test_unknown_length_reports_total_zero_but_still_finishes_at_100(settings, monkeypatch):
    payload = b"Y" * (64 * 1024 * 4)
    app = Application(settings)
    events = _wire_download(app, monkeypatch, payload, with_length=False)

    result = app.bridge.call("applicationUpdate.download")
    assert result["ok"], result
    progress = [data for event, data in events
                if event == "applicationUpdate.progress"]
    assert progress, "progress events must fire even without a length"
    assert all(p["total"] == 0 for p in progress), progress
    assert progress[-1]["percentage"] == 100, progress[-1]
    assert progress[-1]["downloaded"] == len(payload), progress[-1]


def test_progress_payload_keys_are_exactly_the_documented_set(settings, monkeypatch):
    payload = b"Z" * 1024
    app = Application(settings)
    events = _wire_download(app, monkeypatch, payload)
    app.bridge.call("applicationUpdate.download")
    progress = [data for event, data in events if event == "applicationUpdate.progress"]
    assert progress, "expected at least the final event"
    for event_payload in progress:
        assert set(event_payload) == {"sizeShow", "percentage", "downloaded", "total"}, event_payload


# --- resumable downloads (0.2.103) --------------------------------------------------------------
#
# A leftover .part is resumed with a Range request; the final SHA-256 check is
# unchanged, so a resume can only ever yield a verified file or a clean
# failure. Cancel/timeout keep the partial; a hash mismatch deletes it.

def _target_and_part(settings):
    target = settings.download_dir / f"app-{_TOKEN}{_SUFFIX}"
    return target, target.with_suffix(target.suffix + ".part")


def _seed_part(settings, data: bytes):
    target, part = _target_and_part(settings)
    part.parent.mkdir(parents=True, exist_ok=True)
    part.write_bytes(data)
    return target, part


def test_fresh_download_sends_no_range_header(settings, monkeypatch):
    payload = b"F" * 4096
    app = Application(settings)
    _Client.instances.clear()
    _wire_download(app, monkeypatch, payload)
    assert app.bridge.call("applicationUpdate.download")["ok"] is True
    assert _Client.instances and _Client.instances[0].requests == [{}], _Client.instances


def test_resume_sends_range_and_completes(settings, monkeypatch):
    payload = b"P" * 300_000
    app = Application(settings)
    target, part = _seed_part(settings, payload[:100_000])
    _wire_download(app, monkeypatch, payload)
    _Client.instances.clear()
    monkeypatch.setattr(au.httpx, "Client",
                        lambda **kw: _Client(payload[100_000:], status_code=206))
    result = app.bridge.call("applicationUpdate.download")
    assert result["ok"] and result["data"]["code"] == 0, result
    assert _Client.instances[0].requests == [{"Range": "bytes=100000-"}], _Client.instances
    assert target.read_bytes() == payload
    assert not part.exists(), ".part must be renamed into place"


def test_server_ignoring_range_restarts_from_zero(settings, monkeypatch):
    """A 200 to a Range request = full body: truncate the garbage partial."""
    payload = b"Q" * 50_000
    app = Application(settings)
    target, _part = _seed_part(settings, b"GARBAGE!" * 2000)   # wrong bytes, wrong length
    _wire_download(app, monkeypatch, payload)
    _Client.instances.clear()
    monkeypatch.setattr(au.httpx, "Client",
                        lambda **kw: _Client(payload, status_code=200))
    result = app.bridge.call("applicationUpdate.download")
    assert result["ok"] and result["data"]["code"] == 0, result
    assert _Client.instances[0].requests == [{"Range": "bytes=16000-"}]
    assert target.read_bytes() == payload, "garbage partial must not leak into the result"


def test_resume_hash_mismatch_deletes_the_partial(settings, monkeypatch):
    payload = b"R" * 120_000
    app = Application(settings)
    target, part = _seed_part(settings, payload[:60_000])
    _wire_download(app, monkeypatch, payload)
    wrong_tail = b"W" * 60_000     # right length, wrong bytes
    monkeypatch.setattr(au.httpx, "Client",
                        lambda **kw: _Client(wrong_tail, status_code=206))
    result = app.bridge.call("applicationUpdate.download")
    assert result["ok"] is False or result["data"]["code"] != 0, result
    assert "完整性校验失败" in result["data"]["msg"], result["data"]
    assert not part.exists(), "a corrupt partial can never verify — it must be deleted"
    assert not target.exists()


def test_cancel_keeps_the_partial_for_the_next_attempt(settings, monkeypatch):
    payload = b"C" * 200_000
    app = Application(settings)
    target, part = _seed_part(settings, payload[:50_000])
    _wire_download(app, monkeypatch, payload)
    updater = app.application_updater

    class _CancellingResp(_Resp):
        def iter_bytes(self, chunk_size=65536):
            yield self._p[:chunk_size]
            updater._cancelled.set()          # user pressed cancel mid-stream
            yield self._p[chunk_size:]

    class _CancellingClient(_Client):
        def stream(self, method, url, timeout=None, headers=None):
            self.requests.append(dict(headers or {}))
            return _CancellingResp(self._p, self._cl, 206)

    monkeypatch.setattr(au.httpx, "Client",
                        lambda **kw: _CancellingClient(payload[50_000:]))
    result = app.bridge.call("applicationUpdate.download")
    assert result["ok"] is True and result["data"]["code"] == -2, result
    assert result["data"]["msg"] == "取消更新", result["data"]
    assert part.exists() and part.stat().st_size > 50_000, \
        "the partial must survive a cancel so the next attempt resumes"
    assert not target.exists()
    updater._cancelled.clear()


def test_complete_partial_verifies_without_any_request(settings, monkeypatch):
    """Crash after the last byte but before rename: verify locally, no HTTP."""
    payload = b"D" * 80_000
    app = Application(settings)
    target, part = _seed_part(settings, payload)      # the WHOLE file is the .part
    _wire_download(app, monkeypatch, payload)
    _Client.instances.clear()
    result = app.bridge.call("applicationUpdate.download")
    assert result["ok"] and result["data"]["code"] == 0, result
    assert _Client.instances == [], "no HTTP client may be constructed"
    assert target.read_bytes() == payload
    assert not part.exists()