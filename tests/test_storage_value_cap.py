"""0.2.150 — storage values are capped (no unbounded host allocations).

The fs plugin caps payloads at 16 MiB and process.run now caps its streams, but
``storage.set`` accepted arbitrarily large values: a confined renderer could make
the host serialise (and fsync) a multi-hundred-MB JSON blob in one RPC call —
the same unbounded-allocation shape those surfaces already refuse. Storage is a
tiny app-config blob; a 1 MiB cap is generous and bounds the damage.

Pinned: a value whose SERIALISED form exceeds the cap is refused with
INVALID_PARAMS (before any write); a value just under the cap lands; the cap
counts the bytes json.dumps produces (the actual write cost).
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.bridge import BridgeError
from fasthtml_desktop.storage import JsonStorage
from fasthtml_desktop.storage.json_store import MAX_VALUE_BYTES


@pytest.fixture
def store(tmp_path):
    s = JsonStorage(tmp_path / "storage.json")
    s.initialize()
    return s


def test_value_just_under_the_cap_lands(store):
    payload = "x" * (MAX_VALUE_BYTES - 32)   # minus the JSON wrapper bytes
    assert store.set("big", payload) is True
    assert store.get("big") == payload


def test_value_over_the_cap_is_refused(store):
    payload = "x" * (MAX_VALUE_BYTES + 1)
    with pytest.raises(BridgeError) as exc:
        store.set("huge", payload)
    assert exc.value.code == "INVALID_PARAMS", exc.value
    # nothing was written
    assert store.get("huge", "absent") == "absent"


def test_cap_counts_the_serialised_bytes_not_the_python_object(store):
    # A compact JSON object of many small fields can easily cross the cap even
    # though no single string is huge — the cap is on what actually gets written.
    fields = {f"k{i}": "v" for i in range(120000)}
    with pytest.raises(BridgeError) as exc:
        store.set("many", fields)
    assert exc.value.code == "INVALID_PARAMS"


def test_existing_small_values_are_unaffected(store):
    store.set("theme", "dark")
    store.set("nested", {"a": [1, 2]})
    assert store.get("theme") == "dark"
    assert store.get("nested") == {"a": [1, 2]}
