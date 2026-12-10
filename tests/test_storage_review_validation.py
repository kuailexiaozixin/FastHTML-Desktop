"""0.2.9 — JsonStorage key safety + review.py input validation.

Two real defects found in 0.2.8 and earlier:

1. JsonStorage._validate_key only checked `isinstance(key, str)`, so empty
   strings, ".", "..", and keys with newlines/NUL were all accepted. Those
   write into the JSON file and collide with JSON-path key-parsing semantics
   (`$..` wildcard, `$.` root) or are silent bugs for path-style callers.

2. post_review_comment forwarded file/line/body verbatim into the JSON
   payload — a non-str file/body or a line < 1 reached the server instead of
   being rejected locally with a diagnosable message.

Each test is a mutation check: revert the 0.2.9 fix in storage/json_store.py
or mcp_tools/review.py and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.bridge import BridgeError
from fasthtml_desktop.storage import JsonStorage
from fasthtml_desktop.mcp_tools.review import post_review_comment


# --- 1. JsonStorage key safety -----------------------------------------------

@pytest.fixture
def store(tmp_path):
    s = JsonStorage(tmp_path / "storage.json")
    s.initialize()
    return s


def test_store_rejects_empty_key(store):
    with pytest.raises(BridgeError, match="空串|纯空白"):
        store.set("", "x")


def test_store_rejects_whitespace_key(store):
    with pytest.raises(BridgeError, match="空串|纯空白"):
        store.set("   ", "x")


def test_store_rejects_dot_keys(store):
    for bad in (".", ".."):
        with pytest.raises(BridgeError, match="\\.|\\.\\.|路径穿越"):
            store.set(bad, "x")


def test_store_rejects_newline_and_nul_key(store):
    for bad in ("a\nb", "a\rb", "a\0b"):
        with pytest.raises(BridgeError, match="换行|NUL|控制字符"):
            store.set(bad, "x")


def test_store_accepts_dotted_business_keys(store):
    """Normal dotted keys (a.b.c) must still work — only EXACT '.'/'..' rejected."""
    for good in ("a.b.c", "user.settings", "theme", "x..y", "..x"):
        store.set(good, 1)
        assert store.get(good) == 1


# --- 2. post_review_comment input validation --------------------------------

def _capture():
    import fasthtml_desktop.mcp_tools.review as rv
    captured = {}
    def _fake_request(server_url, auth_token, method, path, payload=None, timeout=15, parse_json=False):
        captured["payload"] = payload
        return "OK"
    return captured, _fake_request


def test_review_rejects_empty_file(monkeypatch):
    captured, fake = _capture()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.review._http.request", fake)
    for bad in ("", "  "):
        out = post_review_comment("https://x", "tok", bad, 1, "c")
        assert out.startswith("Error: file"), out
    assert "payload" not in captured, "no request should be sent for bad file"


def test_review_rejects_non_int_line(monkeypatch):
    captured, fake = _capture()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.review._http.request", fake)
    for bad in ("1", 1.0, True, None):
        out = post_review_comment("https://x", "tok", "a.py", bad, "c")
        assert out.startswith("Error: line"), out
    assert "payload" not in captured


def test_review_rejects_line_below_one(monkeypatch):
    captured, fake = _capture()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.review._http.request", fake)
    for bad in (0, -1, -100):
        out = post_review_comment("https://x", "tok", "a.py", bad, "c")
        assert out.startswith("Error: line"), out
    assert "payload" not in captured


def test_review_rejects_non_str_body(monkeypatch):
    captured, fake = _capture()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.review._http.request", fake)
    for bad in (1, {"a": 1}, None):
        out = post_review_comment("https://x", "tok", "a.py", 1, bad)
        assert out.startswith("Error: body"), out
    assert "payload" not in captured


def test_review_accepts_valid_input(monkeypatch):
    """A valid comment (including empty body = 'marker only') is sent verbatim."""
    captured, fake = _capture()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.review._http.request", fake)
    out = post_review_comment("https://x", "tok", "a.py", 5, "nice")
    assert out == "OK"
    assert captured["payload"] == {"file": "a.py", "line": 5, "body": "nice"}
    # Empty body is legal (marker-only comment) and must still be sent.
    out2 = post_review_comment("https://x", "tok", "a.py", 1, "")
    assert out2 == "OK"
    assert captured["payload"]["body"] == ""
