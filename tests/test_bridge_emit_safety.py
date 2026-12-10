"""0.2.14 — Bridge.emit() must never raise (fire-and-forget contract).

Before 0.2.14, emit() called `json.dumps(data, allow_nan=False)` unguarded.
Bridge.call catches the same TypeError/ValueError pair and answers
INVALID_RESULT, but emit has no reply channel — so a non-serializable or
NaN payload raised straight into the emitting thread:
  - a progress callback inside a download (ApplicationUpdater's
    applicationUpdate.progress) aborted the download with an opaque message;
  - a business handler emitting mid-RPC surfaced as INTERNAL_ERROR.
emit() also raised when window.evaluate_js ran while pywebview was tearing
the window down, crashing the emitter for an event that had nowhere to land.

0.2.14 makes emit() fire-and-forget as its None return already promised:
serialization and delivery errors are logged and dropped.

Each test is a mutation check: revert the 0.2.14 fix in bridge/__init__.py
and this file goes red.
"""
from __future__ import annotations

import logging

import pytest

from fasthtml_desktop.bridge import Bridge


class _FakeWindow:
    """Duck-typed pywebview window that records evaluate_js calls."""
    def __init__(self, raises=None):
        self.calls: list[str] = []
        self._raises = raises

    def evaluate_js(self, script):
        self.calls.append(script)
        if self._raises is not None:
            raise self._raises


def test_emit_drops_non_serializable_payload():
    bridge = Bridge()
    bridge.set_window(_FakeWindow())
    # A set / an object / a NaN float all used to crash emit().
    for bad in ({1, 2}, object(), float("nan"), float("inf")):
        bridge.emit("progress", bad)  # must not raise


def test_emit_drops_nan_inside_mapping():
    bridge = Bridge()
    bridge.set_window(_FakeWindow())
    bridge.emit("progress", {"percentage": float("nan")})  # must not raise


def test_emit_survives_window_evaluate_failure():
    bridge = Bridge()
    bridge.set_window(_FakeWindow(raises=RuntimeError("window is closing")))
    bridge.emit("done", {"ok": True})  # must not raise


def test_emit_still_delivers_valid_payload():
    bridge = Bridge()
    window = _FakeWindow()
    bridge.set_window(window)
    bridge.emit("progress", {"percentage": 50, "sizeShow": "1 MB"})
    assert window.calls, "valid payload must still be delivered"
    assert "__forgeDispatch" in window.calls[0]


def test_emit_no_window_is_noop():
    bridge = Bridge()  # no window ever set
    bridge.emit("progress", {"ok": True})  # must not raise


def test_emit_logs_on_dropped_payload(caplog):
    bridge = Bridge()
    bridge.set_window(_FakeWindow())
    with caplog.at_level(logging.WARNING, logger="fasthtml_desktop.bridge"):
        bridge.emit("progress", {"percentage": float("nan")})
    assert any("丢弃" in rec.getMessage() or "不可序列化" in rec.getMessage()
               for rec in caplog.records), [r.getMessage() for r in caplog.records]