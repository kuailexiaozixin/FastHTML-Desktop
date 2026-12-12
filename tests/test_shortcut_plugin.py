"""0.2.60 — the fourth official plugin: global hotkeys (Tauri global-shortcut).

The first plugin on an OPTIONAL dependency: a real cross-process keyboard hook
cannot be stdlib-only, so ``shortcut`` rides the same optional-extra contract
as 0.2.54's ``signing`` (pynput, pure Python over ctypes).

Commands (``shortcut.*``):
    shortcut.capability                -> {"available", "backend"}
    shortcut.register {hotkey, event}  -> {"registered": canonical}
    shortcut.unregister {hotkey}       -> {"unregistered": bool}
    shortcut.list                      -> {"registered": [...], "entries": [{hotkey, event}, ...]}

Firing a hotkey emits ``event`` with ``{"hotkey": canonical}`` through the
bridge to the PRIMARY window (a hotkey is an app-level concern).

Pinned by tests:
  * strict parsing — an unknown modifier names itself in the error (a silently
    dropped modifier is the worst hotkey bug: the user presses the chord and
    nothing happens);
  * canonical spelling (modifiers sorted, key last) so register/list/remove
    all speak one name;
  * duplicate registration refused; unregistering an unknown hotkey is False;
  * the backend is imported LAZILY — a machine without pynput still builds the
    app, and ``capability`` reports it honestly while ``register`` explains the
    install command;
  * the emit path never raises (0.2.30);
  * gating rides the SAME core_api mechanism.

No test presses a real key: the pynput listener is CONSTRUCTED (so the real
library's mapping/Key surface is exercised against pynput 1.8.x), never driven.
"""
from __future__ import annotations

import sys
import types

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import ShortcutPlugin
from fasthtml_desktop.plugins import shortcut_plugin as sc_mod
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="HK"\nslug="hkt"\nversion="1.0.0"\n'
        'identifier="com.x.hkt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def app(settings):
    a = Application(settings, plugins=[ShortcutPlugin()])
    a.storage.initialize()
    return a


def _call(app, method, params=None):
    return app.bridge.call(method, params)


PYNPUT_PRESENT = sc_mod.ShortcutPlugin._probe() is not None
needs_pynput = pytest.mark.skipif(not PYNPUT_PRESENT, reason="需要 pynput（可选依赖 shortcuts）")


# --- parsing ---------------------------------------------------------------------------------

def test_parse_simple():
    from fasthtml_desktop.plugins.shortcut_plugin import normalize_hotkey, parse_hotkey
    mods, key = parse_hotkey("ctrl+alt+p")
    assert mods == frozenset({"ctrl", "alt"}) and key == "p"
    assert normalize_hotkey(mods, key) == "alt+ctrl+p"


def test_parse_normalises_aliases():
    from fasthtml_desktop.plugins.shortcut_plugin import parse_hotkey
    mods, key = parse_hotkey("Control+Option+A")
    assert mods == frozenset({"ctrl", "alt"}) and key == "a"


def test_parse_special_keys():
    from fasthtml_desktop.plugins.shortcut_plugin import parse_hotkey
    for spec, key in [("ctrl+f1", "f1"), ("cmd+space", "space"),
                      ("super+enter", "enter"), ("ctrl+shift+page_down", "page_down")]:
        assert parse_hotkey(spec)[1] == key, spec


def test_parse_rejects_unknown_modifier():
    from fasthtml_desktop.bridge import BridgeError
    from fasthtml_desktop.plugins.shortcut_plugin import parse_hotkey
    with pytest.raises(BridgeError) as exc:
        parse_hotkey("hyper+p")
    assert "hyper" in str(exc.value), exc.value        # the offender is NAMED


def test_parse_rejects_a_modifier_only_chord():
    from fasthtml_desktop.bridge import BridgeError
    from fasthtml_desktop.plugins.shortcut_plugin import parse_hotkey
    with pytest.raises(BridgeError):
        parse_hotkey("ctrl+alt")


def test_parse_rejects_an_empty_string():
    from fasthtml_desktop.bridge import BridgeError
    from fasthtml_desktop.plugins.shortcut_plugin import parse_hotkey
    for bad in ("", "   "):
        with pytest.raises(BridgeError):
            parse_hotkey(bad)


def test_parse_rejects_a_multi_char_key():
    from fasthtml_desktop.bridge import BridgeError
    from fasthtml_desktop.plugins.shortcut_plugin import parse_hotkey
    with pytest.raises(BridgeError):
        parse_hotkey("ctrl+abc")       # not a special name, not one char


def test_parse_rejects_everything_but_one_key():
    from fasthtml_desktop.bridge import BridgeError
    from fasthtml_desktop.plugins.shortcut_plugin import parse_hotkey
    with pytest.raises(BridgeError):
        parse_hotkey("p")              # no modifier at all


# --- registration over the bridge -------------------------------------------------------------

@needs_pynput
def test_register_list_unregister_round_trip(app):
    reg = _call(app, "shortcut.register", {"hotkey": "<ctrl>+<alt>+p", "event": "app.capture"})
    assert reg["ok"] and reg["data"]["registered"] == "alt+ctrl+p", reg
    lst = _call(app, "shortcut.list")
    # 0.2.116: entries[] carries the bound event; `registered` is unchanged.
    assert lst["data"] == {"registered": ["alt+ctrl+p"],
                           "entries": [{"hotkey": "alt+ctrl+p", "event": "app.capture"}]}, lst
    un = _call(app, "shortcut.unregister", {"hotkey": "ctrl+alt+p"})
    assert un["ok"] and un["data"] == {"unregistered": True}, un
    assert _call(app, "shortcut.list")["data"] == {"registered": [], "entries": []}


@needs_pynput
def test_register_starts_a_real_listener(app):
    """Constructed against pynput 1.8.x: the plugin really builds a
    GlobalHotKeys object (whose thread is started)."""
    plugin = app._plugin_names["shortcut"]
    assert _call(app, "shortcut.register",
                 {"hotkey": "ctrl+alt+p", "event": "app.capture"})["ok"]
    assert plugin._listener is not None, "a registration must start a listener"
    # and the daemon flag keeps it from blocking app exit
    assert getattr(plugin._listener, "daemon", False) is True


@needs_pynput
def test_unregister_stops_the_last_listener(app):
    plugin = app._plugin_names["shortcut"]
    _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": "app.capture"})
    _call(app, "shortcut.unregister", {"hotkey": "ctrl+alt+p"})
    assert plugin._listener is None, "the last hotkey removed => listener stopped"


@needs_pynput
def test_double_registration_is_refused(app):
    _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": "app.capture"})
    res = _call(app, "shortcut.register", {"hotkey": "ctrl+alt+P", "event": "app.other"})
    assert res["ok"] is False, res
    assert "已注册" in res["error"]["message"], res["error"]


@needs_pynput
def test_unregister_unknown_is_clean_false(app):
    res = _call(app, "shortcut.unregister", {"hotkey": "ctrl+alt+p"})
    assert res["ok"] and res["data"] == {"unregistered": False}, res


@needs_pynput
def test_closing_stops_the_listener(app):
    plugin = app._plugin_names["shortcut"]
    _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": "app.capture"})
    plugin.on_event("closing")
    assert plugin._listener is None and plugin._hotkeys is None


@needs_pynput
def test_non_closing_event_keeps_the_listener(app):
    plugin = app._plugin_names["shortcut"]
    _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": "app.capture"})
    plugin.on_event("shown")
    assert plugin._listener is not None


@needs_pynput
def test_capability_reports_available(app):
    cap = _call(app, "shortcut.capability")
    assert cap["ok"] and cap["data"]["available"] is True, cap


def test_fire_emit_never_raises_even_without_an_app():
    """The emit path (pynput's thread) must not raise — 0.2.30's discipline."""
    plugin = ShortcutPlugin()
    plugin._app = None                     # no bridge attached
    plugin._fire("app.capture", "ctrl+p")  # must not raise


def test_fire_emits_through_the_bridge(app, monkeypatch):
    plugin = app._plugin_names["shortcut"]
    seen = []
    monkeypatch.setattr(app.bridge, "emit", lambda ev, data: seen.append((ev, data)))
    plugin._fire("app.capture", "alt+ctrl+p")
    assert seen == [("app.capture", {"hotkey": "alt+ctrl+p"})]


# --- the missing-backend contract (the optional extra) -----------------------------------------

def test_missing_backend_reports_capability_falsely(settings, monkeypatch):
    """A machine without pynput still builds the app and reports honestly."""
    app = Application(settings, plugins=[ShortcutPlugin()])
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe", staticmethod(lambda: None))
    cap = app.bridge.call("shortcut.capability")
    assert cap["ok"] and cap["data"] == {"available": False}, cap


def test_missing_backend_register_names_the_extra(settings, monkeypatch):
    app = Application(settings, plugins=[ShortcutPlugin()])
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe", staticmethod(lambda: None))
    res = app.bridge.call("shortcut.register", {"hotkey": "ctrl+alt+p", "event": "x"})
    assert res["ok"] is False, res
    assert res["error"]["code"] == "SHORTCUT_BACKEND_MISSING", res["error"]
    # the message names BOTH the package and the extra to install
    assert "pynput" in res["error"]["message"], res["error"]
    assert "shortcuts" in res["error"]["message"], res["error"]


def test_backend_vanishing_between_capability_and_register(app, monkeypatch):
    """An uninstall mid-session must not leave a half-dead listener."""
    app.bridge.call("shortcut.register", {"hotkey": "ctrl+alt+p", "event": "x"})
    plugin = app._plugin_names["shortcut"]
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe", staticmethod(lambda: None))
    # a second registration rebuilds with the backend gone
    res = app.bridge.call("shortcut.register", {"hotkey": "ctrl+alt+k", "event": "y"})
    assert res["ok"] is False and res["error"]["code"] == "SHORTCUT_BACKEND_MISSING", res
    assert plugin._listener is None, "the dead listener must have been stopped"


# --- validation -----------------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [None, "", "ctrl+abc", "hyper+p", "p"])
def test_bad_hotkey_is_invalid_params(app, bad):
    res = _call(app, "shortcut.register", {"hotkey": bad, "event": "x"})
    assert res["ok"] is False, (bad, res)
    assert res["error"]["code"] == "INVALID_PARAMS", res["error"]


@pytest.mark.parametrize("bad", [None, "", "   "])
def test_bad_event_is_invalid_params(app, bad):
    res = _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": bad})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


# --- capability gating -----------------------------------------------------------------------------

# --- conflict pre-flight (0.2.115): probe before commit, no phantom entries -------------------

class _RecordingBackend:
    """A fake GlobalHotKeys factory recording every construction/start/stop."""

    instances: list = []

    def __init__(self, mapping):
        self.mapping = mapping
        self.daemon = False
        self.started = False
        self.stopped = False
        _RecordingBackend.instances.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True


class _ConflictingBackend:
    """A fake backend whose OS grab refuses (the chord is taken)."""

    def __init__(self, mapping):
        self.mapping = mapping
        self.daemon = False

    def start(self):
        raise OSError("Unable to register hotkey (already in use)")

    def stop(self):
        pass


def test_conflicting_chord_is_refused_before_any_insert(settings, monkeypatch):
    """An OS-held chord: SHORTCUT_CONFLICT, and `list` stays empty (no phantom)."""
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe",
                        staticmethod(lambda: _ConflictingBackend))
    app = Application(settings, plugins=[ShortcutPlugin()])
    res = _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": "snap"})
    assert res["ok"] is False, res
    assert res["error"]["code"] == "SHORTCUT_CONFLICT", res["error"]
    assert "ctrl+alt+p" in res["error"]["message"] or "alt+ctrl+p" in res["error"]["message"], \
        res["error"]
    listed = _call(app, "shortcut.list")["data"]["registered"]
    assert listed == [], listed          # the refusal left NOTHING behind


def test_successful_probe_precedes_the_real_listener(settings, monkeypatch):
    """The commit path: probe (start+stop) first, then the real rebuild."""
    _RecordingBackend.instances.clear()
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe",
                        staticmethod(lambda: _RecordingBackend))
    app = Application(settings, plugins=[ShortcutPlugin()])
    res = _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": "snap"})
    assert res["ok"] and res["data"] == {"registered": "alt+ctrl+p"}, res
    assert len(_RecordingBackend.instances) >= 2, _RecordingBackend.instances
    probe, real = _RecordingBackend.instances[0], _RecordingBackend.instances[-1]
    assert probe.started and probe.stopped, "the probe must start AND stop"
    assert set(probe.mapping) == {"<alt>+<ctrl>+p"}, probe.mapping
    assert real.started and not real.stopped, "the real listener stays up"


def test_probe_failure_keeps_existing_registrations_working(settings, monkeypatch):
    """A refused second chord must not disturb the first (no phantom, hook intact)."""
    _RecordingBackend.instances.clear()
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe",
                        staticmethod(lambda: _RecordingBackend))
    app = Application(settings, plugins=[ShortcutPlugin()])
    assert _call(app, "shortcut.register",
                 {"hotkey": "ctrl+alt+p", "event": "snap"})["ok"] is True
    # now the backend starts conflicting (another app grabbed the next chord)
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe",
                        staticmethod(lambda: _ConflictingBackend))
    res = _call(app, "shortcut.register", {"hotkey": "ctrl+alt+q", "event": "other"})
    assert res["ok"] is False and res["error"]["code"] == "SHORTCUT_CONFLICT", res
    assert _call(app, "shortcut.list")["data"]["registered"] == ["alt+ctrl+p"]


def test_rebuild_start_failure_uses_the_shortcut_error_code(settings, monkeypatch):
    """0.2.115: the listener-start failure code is SHORTCUT_REGISTER_FAILED
    (was NOTIFY_FAILED — a vendored copy-paste from the notify plugin)."""
    class _HalfBackend(_RecordingBackend):
        starts = 0

        def start(self):
            type(self).starts += 1
            if type(self).starts > 1:      # probe passes, rebuild refuses
                raise OSError("boom")
            super().start()

    _RecordingBackend.instances.clear()
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe",
                        staticmethod(lambda: _HalfBackend))
    app = Application(settings, plugins=[ShortcutPlugin()])
    res = _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": "snap"})
    assert res["ok"] is False, res
    assert res["error"]["code"] == "SHORTCUT_REGISTER_FAILED", res["error"]
    # and the failed registration was rolled back (no phantom in list)
    assert _call(app, "shortcut.list")["data"]["registered"] == []


def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[ShortcutPlugin()], core_api=[])
    res = app.bridge.call("shortcut.register", {"hotkey": "ctrl+alt+p", "event": "x"})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


@needs_pynput
def test_list_entries_carry_each_hotkeys_event(app):
    """0.2.116: entries[] binds every chord to the event it fires (sorted)."""
    _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": "app.capture"})
    _call(app, "shortcut.register", {"hotkey": "ctrl+shift+k", "event": "app.kill"})
    data = _call(app, "shortcut.list")["data"]
    assert data["registered"] == ["alt+ctrl+p", "ctrl+shift+k"], data
    assert data["entries"] == [
        {"hotkey": "alt+ctrl+p", "event": "app.capture"},
        {"hotkey": "ctrl+shift+k", "event": "app.kill"},
    ], data


@needs_pynput
def test_list_entries_track_unregister(app):
    _call(app, "shortcut.register", {"hotkey": "ctrl+alt+p", "event": "app.capture"})
    _call(app, "shortcut.unregister", {"hotkey": "ctrl+alt+p"})
    data = _call(app, "shortcut.list")["data"]
    assert data == {"registered": [], "entries": []}, data


@needs_pynput
def test_list_entries_never_report_a_phantom_after_a_refused_register(app):
    """0.2.115's no-phantom rule, read from the entries angle: a chord the OS
    refused must not appear in entries either."""
    # register a second chord under a backend that will refuse the real one:
    # use the conflict backend injected via _probe patching on the plugin.
    plugin = app.plugins[0]

    class _RefusingBackend(_RecordingBackend):
        def start(self):
            raise OSError("taken")

    original_probe = sc_mod.ShortcutPlugin._probe
    try:
        sc_mod.ShortcutPlugin._probe = staticmethod(lambda: _RefusingBackend)
        res = _call(app, "shortcut.register", {"hotkey": "ctrl+alt+q", "event": "x"})
        assert res["ok"] is False and res["error"]["code"] == "SHORTCUT_CONFLICT", res
    finally:
        sc_mod.ShortcutPlugin._probe = original_probe
    assert _call(app, "shortcut.list")["data"]["entries"] == []


def test_plugin_granted_by_core_api(settings, monkeypatch):
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe", staticmethod(lambda: None))
    app = Application(settings, plugins=[ShortcutPlugin()], core_api=["shortcut"])
    res = app.bridge.call("shortcut.unregister", {"hotkey": "ctrl+alt+p"})
    assert res["ok"], res          # an unknown hotkey unregisters cleanly (False)


def test_per_window_narrowing_hides_the_plugin(settings, monkeypatch):
    monkeypatch.setattr(sc_mod.ShortcutPlugin, "_probe", staticmethod(lambda: None))
    app = Application(settings, plugins=[ShortcutPlugin()])
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("shortcut.list", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("shortcut.list", window="main")["ok"] is True


# --- plugin identity ---------------------------------------------------------------------------------

def test_plugin_exposes_the_four_commands(settings):
    app = Application(settings, plugins=[ShortcutPlugin()])
    assert "shortcut" in app.plugin_names
    assert {"shortcut.capability", "shortcut.register", "shortcut.unregister",
            "shortcut.list"} <= set(app.bridge.methods)


def test_plugins_are_exported_from_the_package():
    from fasthtml_desktop.plugins import (
        ClipboardPlugin, NotificationPlugin, ShortcutPlugin, SqlitePlugin)
    assert [p.name for p in (SqlitePlugin, ClipboardPlugin, NotificationPlugin,
                             ShortcutPlugin)] == ["sql", "clipboard", "notify", "shortcut"]


def test_shortcuts_extra_is_declared():
    """The plugin's dependency must be an OPTIONAL extra, not a core one."""
    import pathlib
    import tomllib

    pyproject = pathlib.Path(__file__).resolve().parents[1] / "pyproject.toml"
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    extras = data["project"]["optional-dependencies"]
    assert "shortcuts" in extras, f"a `shortcuts` extra must be declared, got {sorted(extras)}"
    assert any("pynput" in dep for dep in extras["shortcuts"]), extras["shortcuts"]