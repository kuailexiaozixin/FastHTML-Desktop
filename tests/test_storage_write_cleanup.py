"""0.2.21 — JsonStorage._write must clean up its own temp file on failure.

Before 0.2.21, the atomic-write path (temporary.open -> json.dump -> flush ->
fsync -> os.replace) left an orphaned `<name>.part` file behind whenever
anything in that chain raised: a disk-full flush/fsync, a serialization
failure mid-dump, or a process kill. Each failed write then left litter in the
application-data directory (the next write truncates and reuses it with "w",
but a persistently failing write leaves it there forever).

0.2.21 unlinks the temporary on any failure and re-raises, so the committed
storage.json is never corrupted and no residue is left.

Each test is a mutation check: revert the 0.2.21 fix in storage/json_store.py
and this file goes red.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from fasthtml_desktop.storage import JsonStorage


@pytest.fixture
def store(tmp_path):
    s = JsonStorage(tmp_path / "storage.json")
    s.initialize()
    return s


def _part_path(store: JsonStorage) -> Path:
    return store.path.with_suffix(store.path.suffix + ".part")


def test_write_cleans_up_temp_when_replace_fails(store, monkeypatch):
    """A failing os.replace must not leave the .part file behind."""
    def _boom(src, dst):
        raise OSError("disk full (simulated)")
    monkeypatch.setattr(os, "replace", _boom)
    with pytest.raises(OSError, match="disk full"):
        store.set("k", "v")
    assert not _part_path(store).exists(), ".part residue left after a failed write"
    # The previously committed file is untouched.
    assert store.path.exists()


def test_write_cleans_up_temp_when_dump_fails(store, monkeypatch):
    """A failing json.dump (mid-serialisation) must not leave the .part file.

    Calls _write directly: set() rejects non-serializable values upstream via
    _validate_value (an existing defence), so the _write cleanup contract is
    exercised at its own level.
    """
    import fasthtml_desktop.storage.json_store as js

    def _partial_dump(value, stream, **kw):
        # Write a few bytes first (like a real partial dump), then fail.
        stream.write("{trunc")
        raise ValueError("cannot serialize (simulated)")
    monkeypatch.setattr(js.json, "dump", _partial_dump)

    with pytest.raises(ValueError, match="cannot serialize"):
        store._write({"k": "v"})
    assert not _part_path(store).exists(), ".part residue left after a partial dump"


def test_write_cleans_up_temp_when_fsync_fails(store, monkeypatch):
    """A failing fsync (disk full) must not leave the .part file behind."""
    import fasthtml_desktop.storage.json_store as js

    def _boom(fileno):
        raise OSError("no space left on device (simulated)")
    monkeypatch.setattr(js.os, "fsync", _boom)

    with pytest.raises(OSError, match="no space left"):
        store.set("k", "v")
    assert not _part_path(store).exists(), ".part residue left after a failed fsync"


def test_successful_write_leaves_no_temp(store):
    """A normal write must not leave any residue (regression)."""
    store.set("k", "v")
    assert not _part_path(store).exists()
    assert store.get("k") == "v"


def test_store_survives_failed_write_then_succeeds(store, monkeypatch):
    """After a failed write the store is still usable and writes cleanly."""
    import fasthtml_desktop.storage.json_store as js
    real_replace = js.os.replace
    calls = {"n": 0}

    def _flaky(src, dst):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("transient (simulated)")
        return real_replace(src, dst)
    monkeypatch.setattr(js.os, "replace", _flaky)

    with pytest.raises(OSError, match="transient"):
        store.set("a", 1)
    assert not _part_path(store).exists()

    # The store still works after the failure.
    store.set("b", 2)
    assert store.get("b") == 2
    assert not _part_path(store).exists()