"""0.2.33 — JsonStorage.delete must not rewrite the file for a missing key.

Before 0.2.33, delete() read the store, popped the key, and _write()d
unconditionally — so deleting a NON-EXISTENT key cost a full fsync + atomic
replace of the whole storage.json (significant IO on a large store), and made
"delete a missing key" fail on a read-only disk even though nothing needed to
change. dict.pop itself does not change semantics for a missing key.

0.2.33 returns False without writing when the key is absent.

Each test is a mutation check: revert the 0.2.33 fix in storage/json_store.py
and this file goes red.
"""
from __future__ import annotations

import os

import pytest

from fasthtml_desktop.storage import JsonStorage


@pytest.fixture
def store(tmp_path):
    s = JsonStorage(tmp_path / "storage.json")
    s.initialize()
    return s


def test_delete_missing_key_does_not_write(store, monkeypatch):
    """Deleting an absent key must not touch the file at all."""
    writes = {"n": 0}
    real_write = store._write

    def _counting(value):
        writes["n"] += 1
        return real_write(value)
    monkeypatch.setattr(store, "_write", _counting)

    assert store.delete("no-such-key") is False
    assert writes["n"] == 0, f"a no-op delete must not write, got {writes['n']} writes"


def test_delete_existing_key_still_writes(store, monkeypatch):
    """A real delete still persists (regression)."""
    store.set("k", "v")
    writes = {"n": 0}
    real_write = store._write

    def _counting(value):
        writes["n"] += 1
        return real_write(value)
    monkeypatch.setattr(store, "_write", _counting)

    assert store.delete("k") is True
    assert writes["n"] == 1, writes
    assert store.get("k") is None


def test_delete_missing_key_keeps_mtime(store):
    """The file's mtime must not change for a no-op delete (no rewrite)."""
    store.set("a", 1)
    before = os.stat(store.path).st_mtime_ns
    assert store.delete("zzz") is False
    after = os.stat(store.path).st_mtime_ns
    assert before == after, (before, after)


def test_delete_missing_key_on_missing_file(tmp_path):
    """A fresh (never-written) store: deleting anything is a clean no-op."""
    s = JsonStorage(tmp_path / "fresh.json")
    assert s.delete("k") is False
    assert not s.path.exists(), "a no-op delete must not even create the file"


def test_delete_is_idempotent(store):
    """Two deletes of the same key: the first True, the second False."""
    store.set("k", 1)
    assert store.delete("k") is True
    assert store.delete("k") is False
    assert store.get("k") is None