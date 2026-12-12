"""0.2.46 — core API registry and lifecycle dispatch live in their own modules.

Before 0.2.46, two more responsibilities sat inline in application.py:
  * the 24-entry dict that IS the core API surface (what the framework exposes);
  * the capability gate loop that filters it (0.2.41's group gate);
  * the no-raise lifecycle dispatch (0.2.30's lesson: a plugin bug must not
    reach pywebview's GUI event loop).

All three moved to their own modules, matching Tauri's separation of the IPC
dispatcher and the event bus from the application object:

  * ``core_api.py``   — ``build_core_api_registry(...)`` returns the dict;
                        ``gate_names(...)`` filters by the 0.2.41 group.
  * ``lifecycle.py``  — ``dispatch(plugins, event, *args)`` is the no-raise
                        event fan-out.

``Application`` keeps the two thin delegates ``_register_core_api`` /
``_emit_lifecycle`` so its public surface is byte-for-byte unchanged.

Each test is a mutation check: revert the 0.2.46 changes in application.py,
core_api.py and lifecycle.py and this file goes red.
"""
from __future__ import annotations

import logging

import pytest

from fasthtml_desktop import Plugin
from fasthtml_desktop.application import Application
from fasthtml_desktop.core_api import build_core_api_registry, gate_names
from fasthtml_desktop.lifecycle import dispatch, LIFECYCLE_EVENTS
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Core"\nslug="core"\nversion="1.0.0"\n'
        'identifier="com.x.core"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


# --- the registry is real data, not a copy --------------------------------

def test_registry_has_all_24_entries(settings):
    app = Application(settings)
    reg = build_core_api_registry(
        system=app.system, storage=app.storage,
        application_updater=app.application_updater,
    )
    assert len(reg) == 24, len(reg)
    assert set(reg) == set(app.bridge.methods), \
        "the registry must be exactly the core surface the app registers"


def test_gate_none_passes_all(settings):
    app = Application(settings)
    reg = build_core_api_registry(
        system=app.system, storage=app.storage,
        application_updater=app.application_updater)
    assert len(gate_names(reg, None)) == 24


def test_gate_empty_set_disables_all(settings):
    app = Application(settings, core_api=[])
    reg = build_core_api_registry(
        system=app.system, storage=app.storage,
        application_updater=app.application_updater)
    assert gate_names(reg, set()) == []


def test_gate_single_group(settings):
    app = Application(settings, core_api=["storage"])
    reg = build_core_api_registry(
        system=app.system, storage=app.storage,
        application_updater=app.application_updater)
    assert set(gate_names(reg, {"storage"})) == \
        {"storage.get", "storage.set", "storage.delete"}


def test_gate_mixed(settings):
    reg = {"a.x": 1, "a.y": 2, "b.x": 3, "c.z": 4}
    assert gate_names(reg, {"a", "b"}) == ["a.x", "a.y", "b.x"]
    assert gate_names(reg, None) == ["a.x", "a.y", "b.x", "c.z"]
    assert gate_names(reg, set()) == []


# --- lifecycle dispatch is no-raise ----------------------------------------

def test_dispatch_reaches_all_plugins(settings):
    seen = []

    class _P(Plugin):
        def on_event(self, event, *args):
            seen.append(event)

    p1, p2 = _P(), _P()
    p1.name, p2.name = "a", "b"
    dispatch([p1, p2], "shown")
    assert seen == ["shown", "shown"], seen


def test_failing_plugin_does_not_crash_dispatch(settings):
    """0.2.30's lesson, now testable without an Application."""
    class _Boom(Plugin):
        name = "boom"
        def on_event(self, event, *args):
            raise RuntimeError("plugin bug")

    seen = []

    class _Ok(Plugin):
        name = "ok"
        def on_event(self, event, *args):
            seen.append(event)

    # must not raise; _ok still runs
    dispatch([_Boom(), _Ok()], "closing")
    assert seen == ["closing"], seen


def test_dispatch_arg_forwarding(settings):
    seen = []

    class _P(Plugin):
        name = "echo"
        def on_event(self, event, *args):
            seen.append((event, args))

    dispatch([_P()], "closing", "extra-arg")
    assert seen == [("closing", ("extra-arg",))], seen


def test_known_lifecycle_events_documented():
    """The three APPLICATION events are pinned (app lifecycle), and the four
    WINDOW events the 0.2.53 deepening added are pinned too — the register is
    closed, so no hidden seventh event exists."""
    assert LIFECYCLE_EVENTS[:3] == ("startup", "shown", "closing")
    assert set(LIFECYCLE_EVENTS[3:]) == {"minimized", "maximized", "restored", "resized"}
    assert len(LIFECYCLE_EVENTS) == 7, LIFECYCLE_EVENTS


# --- the delegates are delegates, not copies ------------------------------

def test_application_no_longer_owns_the_dict(settings):
    """The single source of truth stayed in core_api.py, not application.py.

    0.2.61 moved the split-by-prefix step into ``_build_core_plugins``; the
    structural assertion applies to THAT method now.
    """
    import inspect
    import pathlib

    import fasthtml_desktop.application as app_mod

    code = inspect.getsource(app_mod.Application._build_core_plugins)
    assert "system.getAppInfo" not in code, \
        "the command dict must NOT be inlined in _build_core_plugins either"
    assert "build_core_api_registry" in code, \
        "_build_core_plugins must derive the commands from the module builder"

    src = pathlib.Path(app_mod.__file__).read_text(encoding="utf-8")
    assert "system.getAppInfo" not in src, \
        "the command dict must not exist in application.py at all"


def test_application_no_longer_owns_the_event_loop(settings):
    """The per-plugin try/except lives in lifecycle.dispatch now."""
    import inspect
    code = inspect.getsource(Application._emit_lifecycle)
    assert "except Exception" not in code, \
        "_emit_lifecycle must NOT inline the per-plugin try/except (moved to lifecycle)"
    assert "dispatch" in code, "_emit_lifecycle must delegate to lifecycle.dispatch"


def test_registry_keys_match_core_groups(settings):
    """The four 0.2.41 groups each own exactly 6/12/3/3 of the 24 entries
    (window grew by setSize/setPosition 0.2.91, setFullscreen 0.2.94,
    getMonitor 0.2.97, getAllMonitors 0.2.98, setMonitor 0.2.99)."""
    app = Application(settings)
    reg = build_core_api_registry(
        system=app.system, storage=app.storage,
        application_updater=app.application_updater)
    counts = {}
    for name in reg:
        counts[name.split(".", 1)[0]] = counts.get(name.split(".", 1)[0], 0) + 1
    assert counts == {"system": 6, "window": 12, "storage": 3, "applicationUpdate": 3}, counts