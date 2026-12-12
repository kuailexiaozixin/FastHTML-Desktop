"""0.2.50 — the window.* API can address windows by label (G04 deepening).

0.2.49 built the registry so extra windows EXIST and can be registered, but
the ``window.*`` RPC surface still only ever touched the primary: a second
window could be opened and receive events, yet nothing could minimise,
maximise, restore, fullscreen, close, or read the state of it.

0.2.50 parameterises the six window methods (plus state read) with an optional
``window`` label:

    bridge.call("window.minimize")                       # primary (unchanged)
    bridge.call("window.minimize", {"window": "w2"})     # that window

Design notes
------------
* An empty label resolves to the PRIMARY — byte-for-byte the pre-0.2.50
  behaviour, so every existing caller keeps working;
* a label naming no window is ``INVALID_PARAMS`` (an unresolvable target is a
  caller error; silently dropping it is worse — the 0.2.35 lesson);
* without a registry installed (standalone ``SystemService``) only the primary
  exists, so any non-empty label is refused rather than silently ignored;
* the three dialogs stay primary-only: a dialog is inherently modal to the
  window that opened it, and the JS caller cannot name one.

Each test is a mutation check: revert the 0.2.50 fix in services/system.py or
application.py and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.bridge import BridgeError
from fasthtml_desktop.services import SystemService
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="WA"\nslug="wa"\nversion="1.0.0"\n'
        'identifier="com.x.wa"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakeWindow:
    def __init__(self, label="w"):
        self.label = label
        self.x, self.y, self.width, self.height, self.on_top = 10, 20, 800, 600, False
        self.calls: list[str] = []

    def minimize(self): self.calls.append("minimize")
    def maximize(self): self.calls.append("maximize")
    def restore(self): self.calls.append("restore")
    def toggle_fullscreen(self): self.calls.append("toggle_fullscreen")
    def destroy(self): self.calls.append("destroy")


@pytest.fixture
def service(settings):
    """A SystemService with a registry holding two windows."""
    svc = SystemService(settings, lambda: None)
    app = Application(settings)
    main = _FakeWindow("main")
    second = _FakeWindow("second")
    app.window = main
    app.open_window(second, label="second")
    svc.set_window_registry(app._windows)
    # the provider lambda resolves the primary through the registry
    svc._window = lambda: app._windows.primary
    return svc, main, second


# --- the empty label is the primary (backward compatibility) ------------------

def test_empty_label_hits_the_primary(service):
    svc, main, second = service
    assert svc.minimize_window() is True
    assert main.calls == ["minimize"]
    assert second.calls == []


def test_empty_label_serialisation_like_rpc(service):
    """The exact call the JS bridge makes (no `window` key) hits the primary."""
    svc, main, _ = service
    svc.maximize_window()
    assert main.calls == ["maximize"]


# --- a label addresses that window ---------------------------------------------

def test_label_addresses_the_second_window(service):
    svc, main, second = service
    assert svc.minimize_window(window="second") is True
    assert second.calls == ["minimize"]
    assert main.calls == [], "the primary must not be touched"


@pytest.mark.parametrize("method", [
    "minimize_window", "maximize_window", "restore_window", "toggle_fullscreen",
])
def test_every_window_method_accepts_a_label(service, method):
    svc, _main, second = service
    getattr(svc, method)(window="second")
    assert second.calls, f"{method} did not reach the second window"


def test_close_window_by_label(service):
    svc, _main, second = service
    assert svc.close_window(window="second") is True
    assert second.calls == ["destroy"]
    assert _main.calls == []


def test_get_window_state_by_label(service, monkeypatch):
    import sys as _sys
    from types import SimpleNamespace as _NS

    # 0.2.106: getState gained fullscreen + monitor keys; stub the screen
    # list so the monitor index is deterministic (the fake window's center
    # (410, 320) sits on this one screen -> index 0).
    monkeypatch.setitem(_sys.modules, "webview",
                        _NS(screens=[_NS(x=0, y=0, width=1920, height=1080)]))
    svc, _main, second = service
    state = svc.get_window_state(window="second")
    assert state == {"x": 10, "y": 20, "width": 800, "height": 600, "onTop": False,
                     "fullscreen": False, "maximized": False, "focused": False,
                     "monitor": 0}


def test_primary_is_addressable_by_its_label(service):
    """The primary window is addressable by its own label too."""
    svc, main, _second = service
    svc.maximize_window(window="main")
    assert main.calls == ["maximize"]


# --- an unknown label is a loud failure, not a silent no-op --------------------

def test_unknown_label_is_invalid_params(service):
    svc, main, second = service
    with pytest.raises(BridgeError) as exc:
        svc.minimize_window(window="nope")
    assert exc.value.code == "INVALID_PARAMS", exc.value
    assert "nope" in str(exc.value), exc.value
    # and NOTHING was touched
    assert main.calls == [] and second.calls == []


def test_unknown_label_lists_the_available_labels(service):
    svc, _main, _second = service
    with pytest.raises(BridgeError) as exc:
        svc.maximize_window(window="ghost")
    # the error names what IS available, so a typo is diagnosable
    assert "main" in str(exc.value) and "second" in str(exc.value), exc.value


def test_label_without_a_registry_is_refused(settings):
    """A standalone SystemService has only the primary; any label is refused."""
    primary = _FakeWindow("primary")
    svc = SystemService(settings, lambda: primary)
    with pytest.raises(BridgeError) as exc:
        svc.minimize_window(window="second")
    assert exc.value.code == "INVALID_PARAMS", exc.value
    # but the primary still works
    assert svc.minimize_window() is True
    assert primary.calls == ["minimize"]


# --- through the bridge (the real RPC path) -------------------------------------

def test_rpc_path_default_and_label(settings):
    app = Application(settings)
    main = _FakeWindow("main")
    second = _FakeWindow("second")
    app.window = main
    app.open_window(second, label="second")

    # the exact envelope the JS bridge sends for a single-window app
    ok = app.bridge.call("window.minimize", None)
    assert ok["ok"] and ok["data"] is True, ok
    assert main.calls == ["minimize"] and second.calls == []

    # and the labelled variant
    ok2 = app.bridge.call("window.minimize", {"window": "second"})
    assert ok2["ok"], ok2
    assert second.calls == ["minimize"]


def test_rpc_unknown_label_is_a_clean_error(settings):
    """An unknown label must surface as INVALID_PARAMS, not INTERNAL_ERROR."""
    app = Application(settings)
    app.window = _FakeWindow("main")
    res = app.bridge.call("window.minimize", {"window": "ghost"})
    assert res["ok"] is False, res
    assert res["error"]["code"] == "INVALID_PARAMS", res["error"]


def test_dialogs_stay_primary_only(settings):
    """A dialog is modal to its opener and the JS caller cannot name one —
    their signatures must NOT have gained a `window` parameter."""
    import inspect
    from fasthtml_desktop.services import system as sysmod

    for name in ("open_file_dialog", "save_file_dialog", "select_directory"):
        sig = inspect.signature(getattr(sysmod.SystemService, name))
        assert "window" not in sig.parameters, f"{name} must stay primary-only"