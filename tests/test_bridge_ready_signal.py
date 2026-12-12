"""0.2.141 — the JS side gets a Python-side bridge readiness event.

``forge.ready()`` waits for the ``pywebviewready`` DOM event. That event tells
the page the js_api object exists, but not that the Python bridge behind it
has finished wiring (storage init, plugin setup). Until now the page had no
forward signal: it could receive ``pywebviewready`` and still call into a
bridge that was not ready, or wait with no way to distinguish "js_api
mounted" from "bridge serving".

Pinned here:
  * ``Bridge.readiness()`` returns a truthy payload describing the bridge
    (readiness + registered method count);
  * ``JavascriptAPI.ready()`` exposes it to the page;
  * ``runners.create_window`` emits ``bridge.ready`` exactly once when the
    window is ``shown`` — after js_api is attached and the bridge has a
    window;
  * the emission is fire-and-forget: a window whose evaluate_js raises must
    not break startup (0.2.30 / 0.2.31 emit discipline).
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application, api_method
from fasthtml_desktop.bridge import Bridge, JavascriptAPI
from fasthtml_desktop.runners import create_window
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="RD"\nslug="rdt"\nversion="1.0.0"\n'
        'identifier="com.x.rdt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def test_bridge_readiness_reports_methods():
    bridge = Bridge()

    class _Api:
        @api_method("test.ready")
        def _ready(self):
            return True

    bridge.register_api(_Api())
    payload = bridge.readiness()
    assert payload["ready"] is True, payload
    assert payload["methods"] == len(bridge._methods) == 1, payload


def test_javascript_api_exposes_a_ready_signal():
    bridge = Bridge()
    payload = JavascriptAPI(bridge).ready()
    assert payload["ready"] is True, payload
    assert payload["methods"] == len(bridge._methods), payload


class _List:
    def __init__(self):
        self.items = []

    def __iadd__(self, item):
        self.items.append(item)
        return self

    def fire(self, *_a):
        for item in self.items:
            item(*_a)


class _Events:
    def __init__(self):
        self.shown = _List()
        self.closing = None


class _Screen:
    width = 1440
    height = 900


class _Webview:
    screens = [_Screen()]

    def start(self, debug=False, icon=None):
        return None


class _Window:
    def __init__(self):
        self.events = _Events()
        self.evaluate_calls: list[str] = []

    def evaluate_js(self, script):
        self.evaluate_calls.append(script)


class _BrokenWindow(_Window):
    def evaluate_js(self, script):
        raise RuntimeError("window is closing")


def test_runners_emit_bridge_ready_on_shown(settings, monkeypatch):
    from fasthtml_desktop.desktop import runtime_bridge

    monkeypatch.setattr(runtime_bridge, "install_focus_poll",
                        lambda *a, **kw: None)
    window = _Window()
    monkey_webview = _Webview()
    monkey_webview.create_window = lambda **kw: window
    app = Application(settings)

    create_window(app, monkey_webview, dev=False)
    assert window.evaluate_calls == []      # nothing before the window is shown

    window.events.shown.fire()
    assert len(window.evaluate_calls) == 1, window.evaluate_calls
    emitted = window.evaluate_calls[0]
    assert "__forgeDispatch" in emitted, emitted
    assert "bridge.ready" in emitted, emitted
    assert '"ready": true' in emitted.replace("'", '"'), emitted


def test_bridge_ready_emission_is_best_effort(settings, monkeypatch):
    from fasthtml_desktop.desktop import runtime_bridge

    monkeypatch.setattr(runtime_bridge, "install_focus_poll",
                        lambda *a, **kw: None)
    window = _BrokenWindow()
    webview = _Webview()
    webview.create_window = lambda **kw: window
    app = Application(settings)

    create_window(app, webview, dev=False)
    window.events.shown.fire()   # must not raise despite evaluate_js failing