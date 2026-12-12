"""0.2.131 — staged relaunch: the verified update survives the process boundary.

``download.installed`` (0.2.130) told the RUNNING app. This file pins the
durable half: a verified download stages ``.forge-relaunch.json`` in the
download dir; the next Application reads it back (``app.staged_relaunch``)
and ``consume_staged_relaunch()`` takes it exactly once. Failures and cancels
stage nothing; a corrupt marker surfaces (module level) but never bricks
startup (Application level).

Each test is a mutation check: revert the staging and this file goes red.
"""
from __future__ import annotations

import hashlib
from types import SimpleNamespace

import pytest

import fasthtml_desktop.update.application_update as au
from fasthtml_desktop import Application
from fasthtml_desktop.settings import Settings
from fasthtml_desktop.update.application_update import ApplicationUpdater
from fasthtml_desktop.update.relaunch import (
    clear_staged,
    marker_path,
    read_staged,
    stage_relaunch,
)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="RL"\nslug="rlt"\nversion="1.0.0"\n'
        'identifier="com.x.rlt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    s.app_data_dir.mkdir(parents=True, exist_ok=True)
    s.download_dir.mkdir(parents=True, exist_ok=True)
    return s


# --- the marker module ---------------------------------------------------------------------------

def test_stage_and_read_round_trip(settings):
    payload = {"downloadPath": "/x/app.exe", "name": "app.exe",
               "manifest": {"code": 0}}
    path = stage_relaunch(settings.download_dir, payload)
    assert path == marker_path(settings.download_dir) and path.is_file()
    got = read_staged(settings.download_dir)
    assert got is not None
    assert got["downloadPath"] == "/x/app.exe" and got["name"] == "app.exe", got
    assert got["manifest"] == {"code": 0}, got
    assert "stagedAt" in got, got            # stamped by the stager


def test_stage_is_atomic_in_shape(tmp_path):
    """A second stage replaces the first wholesale (no torn merge)."""
    stage_relaunch(tmp_path, {"downloadPath": "/a", "name": "a", "manifest": {}})
    stage_relaunch(tmp_path, {"downloadPath": "/b", "name": "b", "manifest": {}})
    assert read_staged(tmp_path)["name"] == "b"
    assert not (tmp_path / ".forge-relaunch.tmp").exists()


def test_read_missing_is_none(settings):
    assert read_staged(settings.download_dir) is None


def test_clear_staged_reports_what_it_did(settings):
    assert clear_staged(settings.download_dir) is False
    stage_relaunch(settings.download_dir, {"downloadPath": "/x", "name": "x", "manifest": {}})
    assert clear_staged(settings.download_dir) is True
    assert read_staged(settings.download_dir) is None


def test_corrupt_marker_raises_by_name(settings):
    marker_path(settings.download_dir).write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="损坏的 relaunch 标记"):
        read_staged(settings.download_dir)


def test_non_object_marker_raises(settings):
    marker_path(settings.download_dir).write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(ValueError, match="顶层不是 JSON 对象"):
        read_staged(settings.download_dir)


# --- download staging ----------------------------------------------------------------------------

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
        yield self._p


def _fake_updater(tmp_path, monkeypatch, on_event=True):
    payload = b"X" * 4096
    s = SimpleNamespace()
    s.download_dir = tmp_path / "dl"
    s.project = SimpleNamespace(name="A", version="1.0", slug="a")
    s.application_update = SimpleNamespace(enabled=True, release_url="https://x",
                                            channel="", public_key="",
                                            check_interval_seconds=0,
                                            check_on_startup=False)

    def _factory(**kw):
        class _Client:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def stream(self, method, url, timeout=None, headers=None):
                return _Resp(payload)
        return _Client()

    monkeypatch.setattr(au.httpx, "Client", _factory)
    events = []
    updater = ApplicationUpdater(
        s, progress=lambda _p: None,
        on_event=(lambda e, p: events.append((e, p))) if on_event else None)
    digest = "sha256:" + hashlib.sha256(payload).hexdigest()
    asset = {"name": "app-windows.exe", "browser_download_url": "https://x/a",
             "digest": digest, "size": len(payload)}
    updater.check = lambda: {"code": 0, "msg": "有新版", "assets": [asset]}
    return updater, events, s


def test_successful_download_stages_the_marker(tmp_path, monkeypatch):
    updater, events, settings_ns = _fake_updater(tmp_path, monkeypatch)
    result = updater.download()
    assert result["code"] == 0, result
    staged = read_staged(settings_ns.download_dir)
    assert staged is not None, "a verified download must stage for next boot"
    assert staged["name"] == "app-windows.exe", staged
    assert staged["downloadPath"] == result["downloadPath"], staged
    assert staged["manifest"]["assets"][0]["name"] == "app-windows.exe", staged
    assert any(e == "download.installed" for e, _ in events), events


def test_bare_updater_without_event_sink_still_stages(tmp_path, monkeypatch):
    """Staging is filesystem state, independent of the event sink (0.2.131)."""
    updater, _events, settings_ns = _fake_updater(tmp_path, monkeypatch,
                                                  on_event=False)
    result = updater.download()
    assert result["code"] == 0, result
    assert read_staged(settings_ns.download_dir) is not None


# --- Application startup read-back -------------------------------------------------------------

def test_application_reads_the_staged_marker_at_startup(settings):
    stage_relaunch(settings.download_dir, {
        "downloadPath": "/x/app.exe", "name": "app.exe",
        "manifest": {"code": 0}, "stagedAt": "2026-12-12T00:00:00+00:00"})
    app = Application(settings)
    assert app.staged_relaunch is not None
    assert app.staged_relaunch["name"] == "app.exe", app.staged_relaunch


def test_consume_takes_the_marker_exactly_once(settings):
    stage_relaunch(settings.download_dir, {
        "downloadPath": "/x/app.exe", "name": "app.exe", "manifest": {"code": 0}})
    app = Application(settings)
    first = app.consume_staged_relaunch()
    assert first is not None and first["name"] == "app.exe", first
    assert app.staged_relaunch is None
    assert read_staged(settings.download_dir) is None      # file cleared too
    assert app.consume_staged_relaunch() is None           # second take: nothing


def test_no_marker_means_no_staged_relaunch(settings):
    app = Application(settings)
    assert app.staged_relaunch is None
    assert app.consume_staged_relaunch() is None


def test_corrupt_marker_never_bricks_startup(settings):
    marker_path(settings.download_dir).write_text("{broken", encoding="utf-8")
    app = Application(settings)        # must not raise
    assert app.staged_relaunch is None
