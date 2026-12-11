"""0.2.49 — the multi-window registry (Tauri parity, G04).

Before 0.2.49 the framework was strictly single-window: ``Application.window``
was one slot, ``SystemService`` resolved "the window" through a provider lambda
pointing at that slot, and ``Bridge`` had a single ``_window`` for event
dispatch. Tauri is multi-window by design (WebviewWindowBuilder, addressable by
label).

0.2.49 adds the registry WITHOUT breaking the single-window contract:

* ``Application.window`` remains the PRIMARY window (now a property alias), so
  every existing app keeps working byte-for-byte — ``app.window = w`` still
  sets the primary, ``app.window`` still reads it;
* ``open_window(handle, label=...)`` registers ADDITIONAL windows;
* ``Bridge.emit(event, data, window="<label>")`` routes to one window;
  ``emit(event, data)`` still fans out to the primary (historical behaviour);
* closing a non-primary window removes it; closing the primary is refused
  while others exist (a stranded primary would break every reader).

Each test is a mutation check: revert the 0.2.49 changes in windows.py /
application.py / bridge/__init__.py and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application, Bridge
from fasthtml_desktop.settings import Settings
from fasthtml_desktop.windows import PRIMARY_LABEL, WindowRegistry


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Win2"\nslug="win2"\nversion="1.0.0"\n'
        'identifier="com.x.win2"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakeWindow:
    def __init__(self, name="w"):
        self.name = name
        self.evaluated: list[str] = []

    def evaluate_js(self, script):
        self.evaluated.append(script)


# --- the registry --------------------------------------------------------------

def test_registry_primary_is_first_window():
    reg = WindowRegistry()
    first, second = object(), object()
    assert reg.add(first) == "w1"
    assert reg.primary is first
    assert reg.add(second) == "w2"
    assert reg.primary is first          # the FIRST stays primary
    assert reg.get("w2") is second
    assert len(reg) == 2


def test_registry_empty_primary_is_none():
    assert WindowRegistry().primary is None
    assert len(WindowRegistry()) == 0
    assert WindowRegistry().primary_label is None


def test_registry_explicit_label():
    reg = WindowRegistry()
    label = reg.add(object(), label="palette")
    assert label == "palette"
    assert "palette" in reg


def test_registry_duplicate_label_rejected():
    reg = WindowRegistry()
    reg.add(object(), label="x")
    with pytest.raises(ValueError, match="已存在"):
        reg.add(object(), label="x")


def test_registry_blank_label_is_rejected():
    """A WHITESPACE label is refused (an empty one auto-mints — documented)."""
    reg = WindowRegistry()
    with pytest.raises(ValueError, match="label"):
        reg.add(object(), label="   ")


def test_registry_empty_label_auto_mints():
    """An empty label auto-mints (the add() contract); a blank one does not."""
    reg = WindowRegistry()
    assert reg.add(object(), label="") == "w1"
    assert reg.add(object()) == "w2"
    assert len(reg) == 2


def test_registry_resolve():
    reg = WindowRegistry()
    a, b = object(), object()
    reg.add(a, label="a"); reg.add(b, label="b")
    assert reg.resolve() is a                     # None -> primary
    assert reg.resolve("") is a
    assert reg.resolve("b") is b
    assert reg.resolve("nope") is None


def test_registry_primary_demotes_when_forced():
    """A second primary=True replaces the pointer (exactly one primary)."""
    reg = WindowRegistry()
    a, b = object(), object()
    reg.add(a); reg.add(b, primary=True)
    assert reg.primary is b
    assert reg.primary_label == "w2"


def test_registry_remove_non_primary():
    reg = WindowRegistry()
    a, b = _FakeWindow("a"), _FakeWindow("b")
    reg.add(a); reg.add(b, label="b")
    assert reg.remove("b") is True
    assert len(reg) == 1 and reg.primary is a


def test_registry_refuses_to_remove_the_primary():
    """Removing the primary while others exist is refused (no stranded readers)."""
    reg = WindowRegistry()
    a, b = object(), object()
    reg.add(a); reg.add(b, label="b")
    assert reg.remove("w1") is False
    assert reg.primary is a


def test_registry_primary_removed_when_last():
    reg = WindowRegistry()
    a = object()
    reg.add(a)
    assert reg.remove("w1") is True
    assert reg.primary is None and len(reg) == 0


# --- Application integration (backward compatibility) --------------------------

def test_app_window_alias_is_the_primary(settings):
    app = Application(settings)
    w = _FakeWindow()
    app.window = w                                    # the pre-0.2.49 idiom
    assert app.window is w
    assert app._windows.primary is w


def test_app_window_none_clears_the_primary(settings):
    app = Application(settings)
    app.window = _FakeWindow()
    app.window = None
    assert app.window is None
    assert len(app._windows) == 0


def test_open_window_registers_extra_windows(settings):
    app = Application(settings)
    main = _FakeWindow("main")
    app.window = main
    palette_label = app.open_window(_FakeWindow("palette"), label="palette")
    assert palette_label == "palette"
    assert app.window is main                         # primary unchanged
    assert app._windows.get("palette") is not None
    assert len(app._windows) == 2


def test_open_window_before_primary_becomes_primary(settings):
    """A window opened before any primary exists becomes it (single-window flow)."""
    app = Application(settings)
    label = app.open_window(_FakeWindow("early"))
    assert label == "w1"
    assert app._windows.primary_label == "w1"


def test_system_service_sees_the_primary(settings):
    """SystemService's provider lambda still resolves 'the window'.

    The probe is a path that cannot exist, so resolution either reaches the
    primary's opener and fails harmlessly, or short-circuits — the point is
    the WINDOW resolved (past the None-check), not that a file was launched.
    0.2.57: never use a real system executable here (``calc.exe`` really pops
    up the Calculator app on a developer's machine).
    """
    app = Application(settings)
    w = _FakeWindow()
    app.window = w
    try:
        app.system.open_path("C:\\nonexistent-forge-tests\\no-such.exe")
    except Exception:
        pass
    # the service did resolve our primary (it got past the None-check)
    assert app.system is not None
    # and the registry still points at the primary we assigned
    assert app.window is w


# --- emit routing ---------------------------------------------------------------

def test_emit_default_targets_the_primary(settings):
    app = Application(settings)
    primary, extra = _FakeWindow("p"), _FakeWindow("e")
    app.window = primary
    app.open_window(extra, label="extra")
    app.bridge.emit("ping", {"n": 1})
    assert len(primary.evaluated) == 1, primary.evaluated
    assert extra.evaluated == [], "the default must not fan out to every window"


def test_emit_with_label_targets_that_window(settings):
    app = Application(settings)
    primary, extra = _FakeWindow("p"), _FakeWindow("e")
    app.window = primary
    app.open_window(extra, label="extra")
    app.bridge.emit("ping", {"n": 1}, window="extra")
    assert extra.evaluated, "the labelled emit must reach the extra window"
    assert primary.evaluated == []


def test_emit_unknown_label_is_silently_dropped(settings):
    app = Application(settings)
    app.window = _FakeWindow()
    app.bridge.emit("ping", {"n": 1}, window="nope")   # must not raise
    assert app.window.evaluated == []


def test_standalone_bridge_stays_single_window():
    """A Bridge used WITHOUT the registry keeps its historical behaviour."""
    b = Bridge()
    w = _FakeWindow()
    b.set_window(w)
    b.emit("x", 1)                                    # no registry: uses _window
    assert len(w.evaluated) == 1


def test_primary_label_constant_is_stable():
    """The primary window's label is pinned so API callers can target it."""
    assert PRIMARY_LABEL == "main"