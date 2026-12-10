"""0.2.30 — _on_shown must not let storage initialisation kill the window.

Before 0.2.30, Application._on_shown called self.storage.initialize() with no
error handling. That callback runs inside pywebview's event dispatch, and
initialize() touches the filesystem (mkdir + atomic write), so a read-only
profile, a full disk, or a permission error raised INTO the GUI event loop —
which on some backends silently terminates the window the user is looking at.

0.2.30 catches the failure, logs it once, and lets the window keep running:
storage.get/set report their own per-call error, so the app stays alive.

Each test is a mutation check: revert the 0.2.30 fix in application.py and this
file goes red.
"""
from __future__ import annotations

import logging
from pathlib import Path

import pytest

from fasthtml_desktop.application import Application
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Shown"\nslug="shown"\nversion="1.0.0"\n'
        'identifier="com.x.shown"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _BoomStorage:
    """A storage whose initialize() always fails (read-only / disk full)."""
    def initialize(self):
        raise OSError(13, "Permission denied (simulated)")


def test_on_shown_survives_storage_failure(settings, monkeypatch, caplog):
    """A storage failure must NOT propagate out of the event handler."""
    app = Application(settings)
    monkeypatch.setattr(app, "storage", _BoomStorage())
    with caplog.at_level(logging.ERROR, logger="fasthtml_desktop.application"):
        app._on_shown()          # must not raise
    assert any("存储初始化失败" in r.getMessage() for r in caplog.records), \
        [r.getMessage() for r in caplog.records]


def test_on_shown_still_initializes_on_success(settings):
    """A healthy initialize is still called (regression)."""
    app = Application(settings)
    marker = {"called": False}
    real = app.storage.initialize
    def _spy():
        marker["called"] = True
        return real()
    app.storage.initialize = _spy
    app._on_shown()
    assert marker["called"] is True


def test_on_shown_accepts_pywebview_event_args(settings, monkeypatch):
    """pywebview passes positional args; the signature must swallow them."""
    app = Application(settings)
    monkeypatch.setattr(app, "storage", _BoomStorage())
    app._on_shown("shown-event-object", 1)   # must not raise