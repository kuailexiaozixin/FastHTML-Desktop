"""Application window-chrome integration contract (TDD Prove-It).

WindowChrome was vendored but not wired into Application.run -> it was dead code.
Contract: build_window_kwargs() merges the app's WindowSettings-derived geometry
with an optional advanced WindowChrome, and the caller honours it.
"""

from fasthtml_desktop.application import build_window_kwargs
from fasthtml_desktop.desktop.window_chrome import WindowChrome


def test_build_window_kwargs_defaults():
    kw = build_window_kwargs(width=1024, height=768)
    assert kw["width"] == 1024 and kw["height"] == 768
    assert kw["resizable"] is True


def test_build_window_kwargs_applies_chrome():
    chrome = WindowChrome(frameless=True, transparent=True, zoomable=True, on_top=True)
    kw = build_window_kwargs(width=800, height=600, chrome=chrome)
    assert kw["frameless"] is True
    assert kw["transparent"] is True
    assert kw["zoomable"] is True
    assert kw["on_top"] is True


def test_build_window_kwargs_explicit_geometry_wins():
    chrome = WindowChrome(min_size=(100, 100))
    kw = build_window_kwargs(width=800, height=600, min_size=(400, 300), chrome=chrome)
    assert kw["min_size"] == (400, 300)
