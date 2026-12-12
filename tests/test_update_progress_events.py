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
    def __init__(self, payload, content_length=None):
        self._p = payload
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
    def __init__(self, payload, content_length=None):
        self._p = payload
        self._cl = content_length

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def stream(self, method, url, timeout=None):
        return _Resp(self._p, self._cl)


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