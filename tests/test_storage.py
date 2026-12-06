"""JsonStorage contract — vendored from PPX. Atomic, thread-safe JSON KV store."""

import pytest

from fasthtml_desktop.bridge import BridgeError
from fasthtml_desktop.storage import JsonStorage


@pytest.fixture
def store(tmp_path):
    s = JsonStorage(tmp_path / "storage.json")
    s.initialize()
    return s


def test_initialize_creates_empty_object(tmp_path):
    s = JsonStorage(tmp_path / "sub" / "storage.json")
    s.initialize()
    assert s.path.exists()
    assert s.get("anything", "default") == "default"


def test_set_then_get_roundtrip(store):
    assert store.set("theme", "dark") is True
    assert store.get("theme") == "dark"


def test_get_returns_default_for_missing(store):
    assert store.get("missing", 42) == 42


def test_delete_returns_whether_key_existed(store):
    store.set("k", 1)
    assert store.delete("k") is True
    assert store.delete("k") is False


def test_values_survive_reopen(store):
    store.set("nested", {"a": [1, 2]})
    reopened = JsonStorage(store.path)
    assert reopened.get("nested") == {"a": [1, 2]}


def test_reject_non_string_key(store):
    with pytest.raises(BridgeError) as exc:
        store.get(123)
    assert exc.value.code == "INVALID_PARAMS"


def test_reject_non_json_value(store):
    with pytest.raises(BridgeError) as exc:
        store.set("bad", float("nan"))
    assert exc.value.code == "INVALID_PARAMS"


def test_corrupt_file_raises_json_error(tmp_path):
    # Upstream PPX behaviour: a non-dict / malformed store is a hard error,
    # not silently ignored. We preserve that contract verbatim.
    import json
    p = tmp_path / "storage.json"
    p.write_text("not json", encoding="utf-8")
    s = JsonStorage(p)
    with pytest.raises(json.JSONDecodeError):
        s.get("k")
