"""0.2.28 — build_window_kwargs must validate the FINAL merged min_size.

0.2.8 moved WindowChrome.validate() into as_window_kwargs(), but
build_window_kwargs() then OVERWRITES kw["min_size"] with the caller's value
(explicit geometry beats chrome fields). The min_size that actually reaches
pywebview is therefore the caller's unvalidated value — 0.2.8's guard was
bypassed.

0.2.28 re-validates the merged result: min_size must be a (width, height)
pair of positive ints (bool excluded even though it is an int subclass).
An explicit None still means "let the OS decide".

Each test is a mutation check: revert the 0.2.28 fix in application.py and
this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.application import build_window_kwargs
from fasthtml_desktop.desktop.window_chrome import WindowChrome


def test_default_min_size_is_positive():
    """The default chrome min_size (200, 100) passes through unchanged."""
    kw = build_window_kwargs(800, 600)
    assert kw["min_size"] == (200, 100)
    assert kw["width"] == 800 and kw["height"] == 600


@pytest.mark.parametrize("bad", [
    (0, 100), (100, 0), (-1, 100), (100, -1), (0, 0),
    (1.5, 100), (True, 100), ("100", 100),
])
def test_rejects_bad_explicit_min_size(bad):
    """A non-positive / non-int component must be rejected AFTER the merge."""
    with pytest.raises(ValueError, match="min_size"):
        build_window_kwargs(800, 600, min_size=bad)


def test_rejects_malformed_min_size_tuple():
    """A wrong-shape min_size (not a 2-tuple) is rejected."""
    with pytest.raises(ValueError, match="min_size"):
        build_window_kwargs(800, 600, min_size=(100,))
    with pytest.raises(ValueError, match="min_size"):
        build_window_kwargs(800, 600, min_size="200,100")


def test_accepts_valid_explicit_min_size():
    """A valid explicit min_size overrides the chrome default (regression)."""
    kw = build_window_kwargs(800, 600, min_size=(640, 480))
    assert kw["min_size"] == (640, 480)


def test_chrome_min_size_used_when_no_override():
    """Without an override, the chrome's own min_size is used (regression)."""
    kw = build_window_kwargs(800, 600, chrome=WindowChrome(min_size=(300, 200)))
    assert kw["min_size"] == (300, 200)


def test_invalid_chrome_still_rejected_by_02_08():
    """0.2.8's own guard still fires for a bad chrome (no regression)."""
    with pytest.raises(ValueError):
        build_window_kwargs(800, 600, chrome=WindowChrome(min_size=(0, 0)))
    with pytest.raises(ValueError, match="background_color"):
        build_window_kwargs(800, 600, chrome=WindowChrome(background_color="red"))