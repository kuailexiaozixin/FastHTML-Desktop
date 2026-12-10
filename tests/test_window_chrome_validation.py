"""0.2.8 — WindowChrome validation extension.

0.2.7 and earlier, WindowChrome.validate() only checked min_size. A malformed
background_color (bare colour name, non-hex) or a non-int / negative x/y was
accepted verbatim and forwarded to webview.create_window, where it either
crashes the native backend or silently mis-renders. Also, validate() was
never called from as_window_kwargs(), so an app that built kwargs without
calling validate() bypassed the one existing guard entirely.

0.2.8:
  - validate() now also checks background_color (#RRGGBB only) and x/y
    (int >= 0, or None).
  - as_window_kwargs() runs validate() first, so a bad chrome is rejected
    before it reaches the native window.

Each test is a mutation check: revert the 0.2.8 fix in desktop/window_chrome.py
and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.desktop.window_chrome import WindowChrome


def test_default_chrome_is_valid():
    """A bare WindowChrome() must keep working (regression guard)."""
    chrome = WindowChrome()
    chrome.validate()  # no raise
    kwargs = chrome.as_window_kwargs()
    assert kwargs["background_color"] == "#FFFFFF"


@pytest.mark.parametrize("bad_bg", ["red", "#FFF", "GGGGGG", "#12345", "", "   "])
def test_rejects_invalid_background_color(bad_bg):
    with pytest.raises(ValueError, match="background_color|#RRGGBB"):
        WindowChrome(background_color=bad_bg).validate()


@pytest.mark.parametrize("good_bg", ["#FFFFFF", "#1a2b3c", "#000000", "#ABCDEF"])
def test_accepts_valid_background_color(good_bg):
    WindowChrome(background_color=good_bg).validate()  # no raise


def test_rejects_negative_x():
    with pytest.raises(ValueError, match="x"):
        WindowChrome(x=-1).validate()


def test_rejects_non_int_y():
    with pytest.raises(ValueError, match="y"):
        WindowChrome(y="top").validate()


def test_rejects_bool_as_x():
    """bool is an int subclass; True/False must not pass as a position."""
    with pytest.raises(ValueError, match="x"):
        WindowChrome(x=True).validate()


def test_none_position_is_allowed():
    """x/y = None means 'let the OS decide' and must stay legal."""
    WindowChrome(x=None, y=None).validate()  # no raise


def test_as_window_kwargs_runs_validation():
    """as_window_kwargs() must reject a bad chrome, not forward it (0.2.8)."""
    with pytest.raises(ValueError):
        WindowChrome(background_color="notahexcolor").as_window_kwargs()
    # A good one still returns the full kwargs dict.
    kwargs = WindowChrome().as_window_kwargs()
    assert "min_size" in kwargs and "zoomable" in kwargs
