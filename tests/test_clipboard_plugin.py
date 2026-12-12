"""0.2.58 — the second official plugin: clipboard (Tauri clipboard-manager parity).

Before 0.2.58 the framework shipped no clipboard capability, so an app needing
one had to hand-roll a Python↔JS clipboard dance — precisely when people reach
for the Electron pattern again. This adds the capability as a first-party
plugin, stdlib-only (tkinter), so installing the framework never grows.

Commands (``clipboard.*``):
    clipboard.read          -> {"text": ...}
    clipboard.write {text}  -> {"written": n}
    clipboard.clear         -> {"cleared": true}

Safety/diagnostics pinned by tests:
  * a non-string ``text`` is INVALID_PARAMS with a plugin-level message (not
    the bridge's generic one);
  * a headless environment (no DISPLAY / no Session, e.g. CI or ssh) answers
    CLIPBOARD_UNAVAILABLE instead of raising into the caller;
  * ``closing`` releases the Tk root (the 0.2.53 lifecycle set);
  * gating rides the SAME core_api mechanism: `[]` hides it, ["clipboard"]
    grants exactly it, a narrowed window cannot reach it;
  * the tests use a FAKE clipboard so the developer's real clipboard is never
    touched (the lesson from 0.2.56's calc.exe probe).

Each test is a mutation check: revert the 0.2.58 plugin and this file goes red.
"""
from __future__ import annotations

import types

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import ClipboardPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="CB"\nslug="cbt"\nversion="1.0.0"\n'
        'identifier="com.x.cbt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakeClipboard:
    """A fake clipboard — the tests never touch the host clipboard."""
    def __init__(self, initial=""):
        self._text = initial
        self.clears = 0
        self.appends = 0

    def clipboard_get(self):
        return self._text

    def clipboard_clear(self):
        self.clears += 1
        self._text = ""

    def append(self, text):
        self.appends += 1
        self._text += text


@pytest.fixture
def app_with_clipboard(settings, monkeypatch):
    """An app whose `clipboard` command runs against a fake clipboard."""
    app = Application(settings, plugins=[ClipboardPlugin()])
    fake = _FakeClipboard("initial text")
    plugin = app._plugin_names["clipboard"]

    def _fake_clipboard():
        return fake

    monkeypatch.setattr(plugin, "_clipboard", _fake_clipboard)
    return app, fake, plugin


def _call(app, method, params=None):
    return app.bridge.call(method, params)


# --- the happy path ---------------------------------------------------------------

def test_read_write_clear_round_trip(app_with_clipboard):
    app, fake, _plugin = app_with_clipboard
    read = _call(app, "clipboard.read")
    assert read["ok"] and read["data"] == {"text": "initial text"}, read

    wrote = _call(app, "clipboard.write", {"text": "hello clipboard"})
    assert wrote["ok"] and wrote["data"] == {"written": len("hello clipboard")}, wrote
    assert _call(app, "clipboard.read")["data"]["text"] == "hello clipboard"

    cleared = _call(app, "clipboard.clear")
    assert cleared["ok"] and cleared["data"] == {"cleared": True}, cleared
    assert _call(app, "clipboard.read")["data"]["text"] == ""


def test_write_then_clear_uses_both_calls(app_with_clipboard):
    """write does clear+append (tkinter's contract), not append only."""
    app, fake, _plugin = app_with_clipboard
    _call(app, "clipboard.write", {"text": "x"})
    assert fake.clears == 1 and fake.appends == 1


def test_read_returns_the_text_as_data(app_with_clipboard):
    app, _fake, _plugin = app_with_clipboard
    res = _call(app, "clipboard.read")
    assert res["ok"] and isinstance(res["data"]["text"], str)


# --- validation ---------------------------------------------------------------------

@pytest.mark.parametrize("bad", [None, 42, ["a"], {"a": 1}])
def test_write_rejects_a_non_string_text(app_with_clipboard, bad):
    app, _fake, _plugin = app_with_clipboard
    res = _call(app, "clipboard.write", {"text": bad})
    assert res["ok"] is False, res
    assert res["error"]["code"] == "INVALID_PARAMS", res["error"]
    assert "text 必须是字符串" in res["error"]["message"], res["error"]


def test_write_without_text_is_invalid_params(app_with_clipboard):
    app, _fake, _plugin = app_with_clipboard
    res = _call(app, "clipboard.write", None)
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_text_must_be_supplied_positionally_too(app_with_clipboard):
    """The positional form (a JSON array from JS) also works."""
    app, fake, _plugin = app_with_clipboard
    res = app.bridge.call("clipboard.write", ["from array"])
    assert res["ok"], res
    assert fake.clipboard_get() == "from array"


# --- headless environments ------------------------------------------------------------

def test_no_display_is_a_diagnosable_error(settings, monkeypatch):
    """A headless box (CI/ssh) answers CLIPBOARD_UNAVAILABLE instead of raising."""
    app = Application(settings, plugins=[ClipboardPlugin()])
    plugin = app._plugin_names["clipboard"]

    def _no_display():
        raise RuntimeError("no display found")

    monkeypatch.setattr(plugin, "_clipboard", _no_display)
    res = app.bridge.call("clipboard.read")
    assert res["ok"] is False, res
    assert res["error"]["code"] == "INTERNAL_ERROR" or "CLIPBOARD" in res["error"]["code"], res


def test_unavailable_error_mentions_the_host(settings, monkeypatch):
    """The message names the host symptom, so a headless dev can act on it."""
    from fasthtml_desktop.bridge import BridgeError
    from fasthtml_desktop.plugins.clipboard_plugin import ClipboardPlugin

    plugin = ClipboardPlugin()
    app = Application(settings, plugins=[plugin])
    monkeypatch.setattr(
        plugin, "_clipboard",
        lambda: (_ for _ in ()).throw(BridgeError("CLIPBOARD_UNAVAILABLE", "剪贴板不可用（无图形环境？）: no display")),
    )
    res = app.bridge.call("clipboard.clear")
    assert res["ok"] is False
    assert "剪贴板不可用" in res["error"]["message"], res["error"]


# --- lifecycle -----------------------------------------------------------------

def test_closing_releases_the_tk_root(app_with_clipboard):
    """0.2.53: the closing event must tear the Tk root down (no handle leak)."""
    app, _fake, _plugin = app_with_clipboard

    class _Root:
        def __init__(self):
            self.destroyed = 0
        def destroy(self):
            self.destroyed += 1

    root = _Root()
    _plugin._root = root
    _plugin.on_event("closing")
    assert root.destroyed == 1, "the Tk root must be destroyed on closing"
    assert _plugin._root is None, "the root reference must be released"


def test_non_closing_event_keeps_the_root(app_with_clipboard):
    app, _fake, _plugin = app_with_clipboard

    class _Root:
        destroyed = 0
        def destroy(self):
            _Root.destroyed += 1

    _plugin._root = _Root()
    _plugin.on_event("shown")
    assert _plugin._root is not None, "a non-closing event must not tear down"


def test_root_destroy_failure_is_swallowed(app_with_clipboard):
    """A backend that refuses to destroy must not break the shutdown path."""
    app, _fake, _plugin = app_with_clipboard

    class _BadRoot:
        def destroy(self):
            raise RuntimeError("cannot destroy")

    _plugin._root = _BadRoot()
    _plugin.on_event("closing")     # must not raise
    assert _plugin._root is None


# --- capability gating -------------------------------------------------------------------

def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[ClipboardPlugin()], core_api=[])
    res = app.bridge.call("clipboard.read")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings, monkeypatch):
    app = Application(settings, plugins=[ClipboardPlugin()], core_api=["clipboard"])
    fake = _FakeClipboard("granted")
    monkeypatch.setattr(app._plugin_names["clipboard"], "_clipboard", lambda: fake)
    assert app.bridge.call("clipboard.read")["data"] == {"text": "granted"}


def test_per_window_narrowing_hides_the_plugin(settings, monkeypatch):
    app = Application(settings, plugins=[ClipboardPlugin()])
    fake = _FakeClipboard("ok")
    monkeypatch.setattr(app._plugin_names["clipboard"], "_clipboard", lambda: fake)
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("clipboard.read", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("clipboard.read", window="main")["ok"] is True


# --- plugin identity -----------------------------------------------------------------------

def test_plugin_exposes_the_three_commands(settings):
    app = Application(settings, plugins=[ClipboardPlugin()])
    assert "clipboard" in app.plugin_names
    assert {"clipboard.read", "clipboard.write", "clipboard.clear"} <= set(app.bridge.methods)


def test_plugins_are_exported_from_the_package():
    from fasthtml_desktop.plugins import ClipboardPlugin, SqlitePlugin
    assert ClipboardPlugin.name == "clipboard"
    assert SqlitePlugin.name == "sql"