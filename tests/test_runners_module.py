"""0.2.47 — the run/serve logic lives in runners.py (G05 god-object slice 3/3).

Before 0.2.47, Application.run was a ~50-line body (Linux env vars,
single-instance acquire/release, screen-ratio → window kwargs, the 0.2.42
window-state overlay, window creation, the shown/closing event wiring, the
focus-poll install, webview.start) plus serve() and _start_server() around
the ASGI lifecycle. All of it lived inline in application.py.

0.2.47 moves it to runners.py:
  * start_server_background(app) — the daemon-thread uvicorn start
  * serve_forever(app)          — headless ASGI-only mode
  * create_window(app, webview, dev, chrome, icon) — the full assembly

Application keeps ONLY the one-line delegates run/serve/_start_server, so
its public surface is byte-for-byte unchanged. The single-instance
acquire/release STILL lives in Application.run (it must span the whole run).

Each test is a mutation check: revert the 0.2.47 changes in application.py /
runners.py and this file goes red.
"""
from __future__ import annotations

import inspect

import pytest

from fasthtml_desktop import runners
from fasthtml_desktop.application import Application
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Run"\nslug="run"\nversion="1.0.0"\n'
        'identifier="com.x.run"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


# --- the run/serve logic is in runners, not application ----------------------

def test_run_body_is_a_thin_delegate(settings):
    """Application.run must no longer contain the window-assembly logic."""
    code = inspect.getsource(Application.run)
    # The assembly must be delegated, not inlined:
    assert "_runners.create_window" in code, \
        "Application.run must call runners.create_window"
    # None of these may be back in Application.run (they moved to runners):
    assert "build_window_kwargs" not in code, \
        "window kwargs assembly moved to runners.create_window"
    assert "WEBKIT_DISABLE_COMPOSITING_MODE" not in code, \
        "the Linux env-var setup moved to runners.create_window"
    assert "webview.start" not in code, \
        "webview.start moved to runners.create_window"
    assert "install_focus_poll" not in code, \
        "the focus-poll install moved to runners.create_window"
    # The single-instance contract stays here (see the dedicated test):
    assert "acquire" in code and "release" in code


def test_serve_is_a_thin_delegate(settings):
    code = inspect.getsource(Application.serve)
    assert "server.serve" not in code, \
        "Application.serve must delegate to runners.serve_forever"


def test_start_server_is_a_thin_delegate(settings):
    code = inspect.getsource(Application._start_server)
    assert "server.start_background" not in code, \
        "Application._start_server must delegate to runners.start_server_background"


def test_single_instance_span_stays_in_application(settings):
    """The acquire/release MUST still span the whole run in Application.run —
    moving it into runners would break the single-instance contract."""
    code = inspect.getsource(Application.run)
    assert "acquire" in code and "release" in code, \
        "the single-instance lock must still be held across the run"


# --- runners' public API -----------------------------------------------------

def test_runners_exposes_the_three_functions(settings):
    assert callable(runners.start_server_background)
    assert callable(runners.serve_forever)
    assert callable(runners.create_window)


def test_create_window_signature(settings):
    """The full-assembly function takes the app + webview module + options."""
    sig = inspect.signature(runners.create_window)
    params = list(sig.parameters)
    assert params[0] == "app" and params[1] == "webview", params
    # dev/chrome/icon are keyword-only with the old defaults
    assert sig.parameters["dev"].default is False
    assert sig.parameters["chrome"].default is None
    assert sig.parameters["icon"].default is None


def test_create_window_calls_the_app_delegates(settings):
    """create_window must go through the app's thin delegates (0.2.45/0.2.46),
    not re-inline the moved logic — the god-object split must not regress."""
    import fasthtml_desktop.runners as r
    code = inspect.getsource(r.create_window)
    assert "_restore_window_state" in code, \
        "window-state restore must go through Application._restore_window_state"
    assert "_save_window_state" in code, \
        "window-state save must go through Application._save_window_state"
    assert "_emit_lifecycle" in code, \
        "lifecycle events must go through Application._emit_lifecycle"
    # and it must NOT have re-inlined the logic:
    assert "if self._core_api is not None" not in code
    assert "self.bridge.register(name, handler)" not in code