"""0.2.80 — fs.watch: polling snapshot-diff watching for the fs plugin.

`watch` snapshots a confined directory and, on a daemon thread, emits
`fs.changed` {watchId, path, added, removed, modified} whenever the tree
changes. Deterministic tests drive `_scan_once` directly; one integration
test proves the real polling thread emits.

Each test is a mutation check: revert the 0.2.80 change and this file goes red.
"""
from __future__ import annotations

import threading
import time

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import FilesystemPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="FW"\nslug="fwt"\nversion="1.0.0"\n'
        'identifier="com.x.fwt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def app(settings):
    # a real app initializes storage (creating the data dir) before watching;
    # mirror that here so "." exists to watch.
    settings.app_data_dir.mkdir(parents=True, exist_ok=True)
    a = Application(settings, plugins=[FilesystemPlugin()])
    yield a
    a.plugins[0].on_event("closing")   # never leak watcher threads past the test


def _call(a, method, params=None):
    return a.bridge.call(method, params)


def _watcher(app, watch_id=1):
    return app.plugins[0]._watchers[watch_id]


# --- watch lifecycle ---------------------------------------------------------------------

def test_watch_starts_and_lists(app, settings):
    res = _call(app, "fs.watch", {"path": ".", "debounceMs": 0})
    assert res["ok"], res
    watch_id = res["data"]["watchId"]
    listing = _call(app, "fs.watchers")["data"]
    assert listing == [{"watchId": watch_id,
                         "path": str(settings.app_data_dir.resolve()),
                         "recursive": False}], listing


def test_watch_ids_increase(app):
    a = _call(app, "fs.watch", {"path": ".", "debounceMs": 0})["data"]["watchId"]
    b = _call(app, "fs.watch", {"path": ".", "debounceMs": 0})["data"]["watchId"]
    assert b == a + 1


def test_unwatch_removes(app):
    wid = _call(app, "fs.watch", {"path": ".", "debounceMs": 0})["data"]["watchId"]
    assert _call(app, "fs.unwatch", {"watchId": wid})["data"] == {"removed": True}
    assert _call(app, "fs.unwatch", {"watchId": wid})["data"] == {"removed": False}
    assert _call(app, "fs.watchers")["data"] == []


def test_unwatch_bad_id_is_invalid_params(app):
    res = _call(app, "fs.unwatch", {"watchId": "one"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_closing_stops_all_watchers(app):
    _call(app, "fs.watch", {"path": ".", "debounceMs": 0})
    _call(app, "fs.watch", {"path": ".", "debounceMs": 0})
    plugin = app.plugins[0]
    stops = [w.stop for w in plugin._watchers.values()]
    plugin.on_event("closing")
    assert plugin._watchers == {}
    assert all(s.is_set() for s in stops)


# --- scan diffs (deterministic) -------------------------------------------------------------

def test_scan_detects_added_file(app, settings):
    wid = _call(app, "fs.watch", {"path": ".", "debounceMs": 0})["data"]["watchId"]
    watcher = _watcher(app, wid)
    assert app.plugins[0]._scan_once(watcher) is None      # nothing changed yet
    (settings.app_data_dir / "new.txt").write_text("hi", encoding="utf-8")
    payload = app.plugins[0]._scan_once(watcher)
    assert payload["added"] == ["new.txt"] and payload["removed"] == [] \
        and payload["modified"] == [], payload
    assert payload["watchId"] == wid
    assert app.plugins[0]._scan_once(watcher) is None      # snapshot advanced


def test_scan_detects_modified_and_removed(app, settings):
    target = settings.app_data_dir / "f.txt"
    target.write_text("one", encoding="utf-8")
    wid = _call(app, "fs.watch", {"path": ".", "debounceMs": 0})["data"]["watchId"]
    watcher = _watcher(app, wid)
    target.write_text("one-but-longer", encoding="utf-8")
    payload = app.plugins[0]._scan_once(watcher)
    assert payload["modified"] == ["f.txt"], payload
    target.unlink()
    payload2 = app.plugins[0]._scan_once(watcher)
    assert payload2["removed"] == ["f.txt"], payload2


def test_flat_watch_ignores_nested_changes(app, settings):
    wid = _call(app, "fs.watch", {"path": ".", "debounceMs": 0})["data"]["watchId"]
    watcher = _watcher(app, wid)
    sub = settings.app_data_dir / "sub"
    sub.mkdir()
    (sub / "deep.txt").write_text("x", encoding="utf-8")
    payload = app.plugins[0]._scan_once(watcher)
    # the subdir itself is new (added), its contents are not tracked flat
    assert payload["added"] == ["sub"], payload


def test_recursive_watch_sees_nested_changes(app, settings):
    wid = _call(app, "fs.watch", {"path": ".", "recursive": True, "debounceMs": 0})["data"]["watchId"]
    watcher = _watcher(app, wid)
    sub = settings.app_data_dir / "sub"
    sub.mkdir()
    (sub / "deep.txt").write_text("x", encoding="utf-8")
    payload = app.plugins[0]._scan_once(watcher)
    assert set(payload["added"]) == {"sub", "sub/deep.txt"}, payload


# --- validation -------------------------------------------------------------------------------

def test_watch_missing_path_is_not_found(app):
    res = _call(app, "fs.watch", {"path": "nope"})
    assert res["ok"] is False and res["error"]["code"] == "NOT_FOUND", res


def test_watch_a_file_is_invalid_params(app, settings):
    f = settings.app_data_dir / "file.txt"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("x", encoding="utf-8")
    res = _call(app, "fs.watch", {"path": "file.txt"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_watch_bad_recursive_type_is_invalid_params(app):
    res = _call(app, "fs.watch", {"path": ".", "recursive": "yes"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_watch_outside_the_root_is_refused(app):
    res = _call(app, "fs.watch", {"path": "../outside"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


# --- the real polling thread ---------------------------------------------------------------------

def test_polling_thread_emits_fs_changed(app, settings, monkeypatch):
    """End-to-end: the daemon thread notices a new file and emits fs.changed."""
    emitted: list[tuple] = []
    fired = threading.Event()

    def _record(event, data, window=None):
        emitted.append((event, data))
        fired.set()

    monkeypatch.setattr(app.bridge, "emit", _record)
    wid = _call(app, "fs.watch", {"path": ".", "debounceMs": 0})["data"]["watchId"]
    (settings.app_data_dir / "watched-new.txt").write_text("x", encoding="utf-8")
    assert fired.wait(timeout=5.0), "the polling thread never emitted fs.changed"
    event, data = emitted[0]
    assert event == "fs.changed"
    assert data["watchId"] == wid and "watched-new.txt" in data["added"], data


# --- debounce (0.2.83): changes coalesce until the tree is quiet -----------------------------

def test_default_debounce_defers_until_quiet(app, settings):
    """Default 500ms: first sighting arms the window; emission at quiet+ε."""
    plugin = app.plugins[0]
    wid = _call(app, "fs.watch", {"path": "."})["data"]["watchId"]   # default 500ms
    watcher = _watcher(app, wid)
    (settings.app_data_dir / "later.txt").write_text("x", encoding="utf-8")
    assert plugin._scan_once(watcher, now=100.0) is None        # arms pending
    assert plugin._scan_once(watcher, now=100.3) is None        # still quiet-window
    payload = plugin._scan_once(watcher, now=100.6)             # quiet reached
    assert payload is not None and payload["added"] == ["later.txt"], payload
    assert watcher.pending_since is None


def test_debounce_coalesces_changes_across_polls(app, settings):
    """Two changes inside one window merge into ONE payload."""
    plugin = app.plugins[0]
    wid = _call(app, "fs.watch", {"path": "."})["data"]["watchId"]
    watcher = _watcher(app, wid)
    (settings.app_data_dir / "a.txt").write_text("a", encoding="utf-8")
    assert plugin._scan_once(watcher, now=10.0) is None
    (settings.app_data_dir / "b.txt").write_text("b", encoding="utf-8")
    assert plugin._scan_once(watcher, now=10.3) is None        # still pending
    payload = plugin._scan_once(watcher, now=10.6)
    assert payload is not None
    assert set(payload["added"]) == {"a.txt", "b.txt"}, payload


def test_debounce_revert_cancels_the_pending_event(app, settings):
    """A tree that returns to its snapshot inside the window emits nothing."""
    plugin = app.plugins[0]
    wid = _call(app, "fs.watch", {"path": "."})["data"]["watchId"]
    watcher = _watcher(app, wid)
    victim = settings.app_data_dir / "temp.txt"
    victim.write_text("x", encoding="utf-8")
    assert plugin._scan_once(watcher, now=20.0) is None
    victim.unlink()                                             # revert
    assert plugin._scan_once(watcher, now=21.0) is None         # quiet, but net-zero
    assert watcher.pending_since is None


def test_zero_debounce_emits_immediately(app, settings):
    plugin = app.plugins[0]
    wid = _call(app, "fs.watch", {"path": ".", "debounceMs": 0})["data"]["watchId"]
    watcher = _watcher(app, wid)
    (settings.app_data_dir / "now.txt").write_text("x", encoding="utf-8")
    payload = plugin._scan_once(watcher, now=30.0)
    assert payload is not None and payload["added"] == ["now.txt"], payload


@pytest.mark.parametrize("bad", [-1, 5001, "soon", True])
def test_bad_debounce_ms_is_invalid_params(app, bad):
    res = _call(app, "fs.watch", {"path": ".", "debounceMs": bad})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (bad, res)
    assert "debounceMs" in res["error"]["message"], res["error"]


def test_debounce_max_boundary_is_accepted(app):
    res = _call(app, "fs.watch", {"path": ".", "debounceMs": 5000})
    assert res["ok"], res
    assert app.plugins[0]._watchers[res["data"]["watchId"]].quiet_s == 5.0