"""runtime_bridge full contract — counterpart of wesktop tests/test_runtime_bridge.py.

All functions take duck-typed windows; fakes keep it GUI-free. This file adds the
11 cases missing from test_misc.py to reach parity with wesktop's 13-case suite.
"""

import json
import pytest

from fasthtml_desktop.desktop import runtime_bridge as rb


class FakeEvent:
    def __init__(self):
        self.handlers = []
    def __iadd__(self, h):
        self.handlers.append(h); return self
    def fire(self, *a):
        for h in list(self.handlers):
            h(*a)


class FakeEvents:
    def __init__(self, focus=False):
        if focus:
            self.focused = FakeEvent()


class FakeWindow:
    def __init__(self, *, focus_event=False, native_clear=False, events=True):
        self.evaluated = []
        self.cleared = 0
        self.events = FakeEvents(focus=focus_event) if events else None
        if native_clear:
            self.clear_cache = self._clear
    def evaluate_js(self, js):
        self.evaluated.append(js); return None
    def _clear(self):
        self.cleared += 1


def _fake_urlopen(payload):
    import io
    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): self.close(); return False
    def open_(url, timeout=None):
        return Resp(json.dumps(payload).encode())
    return open_


def test_reload_injects_js():
    w = FakeWindow(); rb.reload(w)
    assert any("location.reload()" in js for js in w.evaluated)


def test_clear_cache_native():
    w = FakeWindow(native_clear=True)
    assert rb.clear_web_cache(w) is True
    assert w.cleared == 1 and w.evaluated == []


def test_clear_cache_js_fallback():
    w = FakeWindow(native_clear=False)
    assert rb.clear_web_cache(w) is False
    assert any("caches" in js for js in w.evaluated)


def test_fetch_build_id_missing_field(monkeypatch):
    monkeypatch.setattr(rb.urllib.request, "urlopen", _fake_urlopen({"name": "x"}))
    assert rb.fetch_build_id("http://x/v") is None


def test_check_and_reload_different(monkeypatch):
    monkeypatch.setattr(rb, "fetch_build_id", lambda *a, **k: "new")
    w = FakeWindow()
    assert rb.check_and_reload(w, "http://x/v", "old") == "new"
    assert any("location.reload()" in js for js in w.evaluated)


def test_check_and_reload_same(monkeypatch):
    monkeypatch.setattr(rb, "fetch_build_id", lambda *a, **k: "same")
    w = FakeWindow()
    assert rb.check_and_reload(w, "http://x/v", "same") == "same"
    assert not any("location.reload()" in js for js in w.evaluated)


def test_check_and_reload_first_observation(monkeypatch):
    monkeypatch.setattr(rb, "fetch_build_id", lambda *a, **k: "first")
    w = FakeWindow()
    assert rb.check_and_reload(w, "http://x/v", None) == "first"
    assert not any("location.reload()" in js for js in w.evaluated)


def test_check_and_reload_probe_failure(monkeypatch):
    monkeypatch.setattr(rb, "fetch_build_id", lambda *a, **k: None)
    w = FakeWindow()
    assert rb.check_and_reload(w, "http://x/v", "old") == "old"
    assert w.evaluated == []


def test_focus_poll_wires_and_fires(monkeypatch):
    monkeypatch.setattr(rb, "fetch_build_id", lambda *a, **k: "v2")
    w = FakeWindow(focus_event=True)
    seen = []
    ok = rb.install_focus_poll(w, "http://x/v", on_change=seen.append, initial_build_id="v1")
    assert ok is True
    w.events.focused.fire()
    assert seen == ["v2"]
    assert any("location.reload()" in js for js in w.evaluated)


def test_focus_poll_no_focus_event():
    assert rb.install_focus_poll(FakeWindow(focus_event=False), "http://x/v") is False


def test_focus_poll_no_events():
    assert rb.install_focus_poll(FakeWindow(events=False), "http://x/v") is False
