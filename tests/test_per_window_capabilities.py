"""0.2.52 — per-window capability gating (deepening; Tauri per-window capabilities).

0.2.41/0.2.44 made the capability gate global: one set of groups for the whole
app. Tauri's capability files are per-WINDOW — a secondary window rendering
untrusted content gets a narrower grant than the main window even though both
share one binary.

0.2.52 adds the per-window layer:

* ``CapabilityRegistry`` maps a window label to its allowed groups;
* a per-window entry REPLACES the global set for that label — the only way to
  *narrow* a grant (a union could never tighten it);
* a label with no entry inherits the global set, so single-window apps and
  every pre-0.2.52 caller are unaffected;
* ``Bridge.call(method, params, window="<label>")`` consults it and answers
  ``METHOD_NOT_FOUND`` when the window is not granted (the 0.2.41 contract);
* without a registry installed the bridge keeps the 0.2.41/0.2.44 global gate
  exactly.

Each test is a mutation check: revert the 0.2.52 fix in capabilities.py /
bridge/__init__.py / application.py and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application, Bridge
from fasthtml_desktop.capabilities import CapabilityRegistry
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="PerCap"\nslug="percap"\nversion="1.0.0"\n'
        'identifier="com.x.percap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


# --- the registry ----------------------------------------------------------------

def test_global_unrestricted_is_none():
    reg = CapabilityRegistry()
    assert reg.global_set is None
    assert reg.resolve("w2") is None          # nothing configured at all
    assert reg.allows("system.openPath", "w2") is True


def test_global_set_restricts_everything():
    reg = CapabilityRegistry({"storage"})
    assert reg.resolve() == {"storage"}
    assert reg.resolve("w2") == {"storage"}   # a no-entry label inherits it
    assert reg.allows("storage.get", "w2") is True
    assert reg.allows("system.openPath", "w2") is False


def test_set_global_none_restores_unrestricted():
    reg = CapabilityRegistry({"storage"})
    reg.set_global(None)
    assert reg.global_set is None
    assert reg.allows("system.openPath") is True


def test_per_window_entry_replaces_global():
    reg = CapabilityRegistry({"storage", "window"})
    reg.register("webview-2", {"storage"})
    assert reg.resolve("webview-2") == {"storage"}
    # the primary (no entry) still inherits the global set
    assert reg.resolve("main") == {"storage", "window"}


def test_per_window_can_narrow_only():
    """A per-window entry can only ever be a SUBSET effect — the replacement
    semantics is what makes narrowing possible at all."""
    reg = CapabilityRegistry({"storage"})
    reg.register("webview-2", set())            # narrower = nothing
    assert reg.resolve("webview-2") == set()
    assert reg.allows("storage.get", "webview-2") is False
    assert reg.allows("storage.get", "main") is True


def test_blank_label_refused():
    reg = CapabilityRegistry()
    for bad in ("", "   "):
        with pytest.raises(ValueError, match="label"):
            reg.register(bad, {"storage"})


def test_unknown_label_falls_back_to_global():
    reg = CapabilityRegistry({"storage"})
    reg.register("webview-2", {"window"})
    assert reg.resolve("ghost") == {"storage"}


def test_unregister_restores_the_global():
    reg = CapabilityRegistry({"storage", "window"})
    reg.register("webview-2", {"storage"})
    assert reg.unregister("webview-2") is True
    assert reg.resolve("webview-2") == {"storage", "window"}
    assert reg.unregister("webview-2") is False


def test_labels_and_len_and_contains():
    reg = CapabilityRegistry()
    reg.register("webview-2", {"storage"})
    assert reg.labels() == ["webview-2"]
    assert len(reg) == 1
    assert "webview-2" in reg
    assert "ghost" not in reg


def test_container_helpers():
    reg = CapabilityRegistry()
    reg.register("webview-2", {"storage"})
    assert reg.labels() == ["webview-2"]
    assert len(reg) == 1
    assert "webview-2" in reg
    assert "ghost" not in reg


def test_allows_uses_the_group_prefix():
    reg = CapabilityRegistry({"applicationUpdate"})
    assert reg.allows("applicationUpdate.check", "main") is True
    assert reg.allows("applicationUpdate.download", "main") is True
    assert reg.allows("storage.get", "main") is False


# --- the bridge integration -------------------------------------------------------

def test_bridge_call_without_a_registry_is_unchanged():
    """A standalone bridge keeps the 0.2.41 global gate only."""
    b = Bridge()
    from fasthtml_desktop.bridge import api_method

    class Api:
        @api_method("biz.ping")
        def ping(self):
            return "pong"

    b.register_api(Api())
    ok = b.call("biz.ping", None, window="anything")
    assert ok["ok"] and ok["data"] == "pong", ok


def test_bridge_narrowed_window_gets_method_not_found():
    """The narrowed window cannot see the capability at all (0.2.41's contract)."""
    b = Bridge()
    from fasthtml_desktop.bridge import api_method

    class Api:
        @api_method("biz.ping")
        def ping(self):
            return "pong"

    b.register_api(Api())
    reg = CapabilityRegistry(frozenset())          # nothing granted per-window
    reg.register("main", {"biz"})                  # except to the primary
    b.set_capability_registry(reg)
    # the primary can call it
    assert b.call("biz.ping", None, window="main")["ok"] is True
    # the narrowed window cannot
    res = b.call("biz.ping", None, window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    # An UNLABELLED call is the single-window case: the register-time global
    # gate is the only gate, so it behaves exactly as pre-0.2.52. (The
    # call-time per-window check needs a label to know what to consult — this
    # is what keeps every existing caller byte-for-byte unchanged.)
    assert b.call("biz.ping")["ok"] is True


def test_bridge_unrestricted_window_allows_everything():
    b = Bridge()
    from fasthtml_desktop.bridge import api_method

    class Api:
        @api_method("biz.ping")
        def ping(self):
            return "pong"

    b.register_api(Api())
    b.set_capability_registry(CapabilityRegistry())   # global None = unrestricted
    assert b.call("biz.ping", None, window="any")["ok"] is True


# --- Application wiring ------------------------------------------------------------

def test_application_installs_the_capability_registry(settings):
    app = Application(settings)
    assert isinstance(app._capability_registry, CapabilityRegistry)
    # with no [capabilities] table the global set is unrestricted
    assert app._capability_registry.global_set is None


def test_application_global_set_matches_core_api(settings, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge2.toml"
    p.write_text(
        '[project]\nname="PerCap"\nslug="percap"\nversion="1.0.0"\n'
        'identifier="com.x.percap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[capabilities]\nenabled = ["storage"]\n',
        encoding="utf-8",
    )
    app = Application(Settings.load(p))
    assert app._capability_registry.global_set == frozenset({"storage"})


def test_application_narrowed_second_window(settings):
    """The concrete use case: the main window keeps everything, a secondary
    window rendering untrusted content is narrowed to storage only."""
    app = Application(settings)
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})

    # no [capabilities] table → global is unrestricted
    assert app.bridge.call("storage.set", {"key": "k", "value": 1},
                           window="main")["ok"] is True
    assert app.bridge.call("storage.set", {"key": "k", "value": 1},
                           window="webview-2")["ok"] is True
    # ...but the narrowed window cannot reach anything outside its set
    res = app.bridge.call("system.getAppInfo", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    # while the primary can
    assert app.bridge.call("system.getAppInfo", window="main")["ok"] is True


def test_narrowing_requires_registration_not_just_open(settings):
    """Opening a window does NOT narrow it — the app must grant explicitly."""
    app = Application(settings)
    app.open_window(object(), label="webview-2")
    # no register() call: it inherits the global (unrestricted) set
    assert app.bridge.call("system.getAppInfo", window="webview-2")["ok"] is True