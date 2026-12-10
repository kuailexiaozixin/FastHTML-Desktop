"""0.2.11 — run_tests input validation (suite/pattern must be strings).

Before 0.2.11, `run_tests` did `if suite: payload["suite"] = suite`, which let
a non-string suite/pattern slip into the JSON payload. A non-str value like
42 reaches the server as `{"suite": 42}` (a silent contract violation the
server has to paper over), and a value json.dumps can't serialize (a set, a
None that slipped through the `if` because it's falsy, an object) crashes
_json.dumps inside _http.request with an opaque TypeError instead of a
diagnosable "Error: ..." message.

0.2.11 validates suite and pattern up front: each must be a string (empty
string is legal = "no filter", matching the old `if suite` truthiness
contract); anything else returns a clean error and no request is sent.

Each test is a mutation check: revert the 0.2.11 fix in mcp_tools/testing.py
and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.mcp_tools.testing import run_tests


def _capture():
    import fasthtml_desktop.mcp_tools.testing as tg
    captured = {}

    def _fake_request(server_url, auth_token, method, path, payload=None,
                      timeout=30, parse_json=False):
        captured["payload"] = payload
        return "OK"

    return captured, _fake_request


def test_run_tests_rejects_non_string_suite(monkeypatch):
    captured, fake = _capture()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.testing._http.request", fake)
    for bad in (42, {"s": 1}, ["a"], None):
        out = run_tests("https://x", "tok", suite=bad)
        assert out.startswith("Error: suite must be a string"), out
    assert "payload" not in captured, "no request sent for bad suite"


def test_run_tests_rejects_non_string_pattern(monkeypatch):
    captured, fake = _capture()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.testing._http.request", fake)
    for bad in (42, {"p": 1}, ["a"], None):
        out = run_tests("https://x", "tok", pattern=bad)
        assert out.startswith("Error: pattern must be a string"), out
    assert "payload" not in captured


def test_run_tests_accepts_valid_input(monkeypatch):
    """Legal string filters are forwarded; empty string stays legal (= no filter)."""
    captured, fake = _capture()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.testing._http.request", fake)
    out = run_tests("https://x", "tok", suite="unit", pattern="test_*.py")
    assert out == "OK"
    assert captured["payload"] == {"suite": "unit", "pattern": "test_*.py"}
    # Empty filters produce an empty payload (no keys), not {"suite": ""}.
    out2 = run_tests("https://x", "tok", suite="", pattern="")
    assert out2 == "OK"
    assert captured["payload"] == {}
