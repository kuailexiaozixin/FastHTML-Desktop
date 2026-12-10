"""0.2.6 — ask_user options input validation.

Before 0.2.6, `ask_user` did `if options: payload["options"] = options`,
which let three different things slip through:
  - None / empty list  -> silently skipped (intended, but indistinguishable)
  - a non-list (str, int, dict) -> sent verbatim into the JSON payload, so
    the server received `{"options": "A"}` instead of `["A"]` — a silent
    contract violation that the dashboard had to paper over.

0.2.6: None/empty -> no options key; non-empty list/tuple of str -> sent
verbatim; anything else -> a clean error string (never a bad payload).

Each test is a mutation check: revert the 0.2.6 fix in mcp_tools/ask_user.py
and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.mcp_tools.ask_user import ask_user


def _capture_payload():
    """Patch _http.request to capture the POST payload without hitting the network."""
    import fasthtml_desktop.mcp_tools.ask_user as au
    captured = {"post_payload": None}
    def _fake_request(server_url, auth_token, method, path, payload=None, timeout=15, parse_json=True):
        if method == "POST":
            captured["post_payload"] = payload
            return {"id": "q-1"}
        # GET poll: answer immediately so ask_user returns before the poll loop.
        return {"status": "answered", "answer": "yes"}
    return captured, _fake_request


def test_ask_user_rejects_non_list_options(monkeypatch):
    """A string/int/dict options value must be rejected, never sent verbatim."""
    captured, fake = _capture_payload()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.ask_user._http.request", fake)
    for bad in ("A", 42, {"A": 1}, ["ok", 7]):
        out = ask_user("https://x", "tok", "s", "b", "r", "q?", options=bad)
        assert out.startswith("Error: options must be"), \
            f"{bad!r} not rejected: {out!r}"
    # The POST payload must never have carried a bad options value.
    assert "options" not in (captured["post_payload"] or {})


def test_ask_user_accepts_list_of_strings(monkeypatch):
    """A proper list of strings is sent verbatim (regression)."""
    captured, fake = _capture_payload()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.ask_user._http.request", fake)
    out = ask_user("https://x", "tok", "s", "b", "r", "q?", options=["A", "B"])
    assert out == "yes"  # reached the answered path, no error
    assert captured["post_payload"]["options"] == ["A", "B"]


def test_ask_user_none_and_empty_options_omitted(monkeypatch):
    """None / empty list -> no options key in the POST payload (regression)."""
    captured, fake = _capture_payload()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.ask_user._http.request", fake)
    ask_user("https://x", "tok", "s", "b", "r", "q?", options=None)
    assert "options" not in (captured["post_payload"] or {})
    ask_user("https://x", "tok", "s", "b", "r", "q?", options=[])
    assert "options" not in (captured["post_payload"] or {})


def test_ask_user_tuple_options_normalized(monkeypatch):
    """A tuple of strings is normalized to a list (JSON has no tuple)."""
    captured, fake = _capture_payload()
    monkeypatch.setattr("fasthtml_desktop.mcp_tools.ask_user._http.request", fake)
    ask_user("https://x", "tok", "s", "b", "r", "q?", options=("A", "B"))
    assert captured["post_payload"]["options"] == ["A", "B"]
    assert isinstance(captured["post_payload"]["options"], list)
