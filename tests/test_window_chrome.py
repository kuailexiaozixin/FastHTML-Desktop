"""WindowChrome contract — vendored from wesktop desktop.py (MIT).

A frozen dataclass whose fields map 1:1 to webview.create_window kwargs, plus
validate() and as_window_kwargs(). Already used indirectly by WindowSettings,
but the explicit advanced-chrome object was missing -> RED.
"""

import pytest

from fasthtml_desktop.desktop.window_chrome import WindowChrome


def test_defaults_are_ordinary_window():
    c = WindowChrome()
    assert c.resizable is True
    assert c.frameless is False
    assert c.zoomable is False
    assert c.min_size == (200, 100)


def test_as_window_kwargs_covers_all_fields():
    c = WindowChrome(frameless=True, transparent=True, on_top=True)
    kw = c.as_window_kwargs()
    assert kw["frameless"] is True
    assert kw["transparent"] is True
    assert kw["on_top"] is True
    assert "resizable" in kw and "zoomable" in kw


def test_validate_rejects_bad_min_size():
    c = WindowChrome(min_size=(0, -5))
    with pytest.raises(ValueError):
        c.validate()


def test_validate_accepts_valid_min_size():
    WindowChrome(min_size=(400, 300)).validate()


def test_frozen():
    c = WindowChrome()
    with pytest.raises(Exception):
        c.resizable = False
