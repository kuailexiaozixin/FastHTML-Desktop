"""0.2.19 — a string file_types must not be exploded into characters.

Before 0.2.19, both open_file_dialog and save_file_dialog did
`file_types=tuple(file_types or ["All files (*.*)"])`. A **string** argument —
the natural call open_file_dialog(file_types="Images (*.png;*.jpg)") — is
turned by tuple() into a tuple of its INDIVIDUAL CHARACTERS (21 one-char
entries), which pywebview forwards to the native dialog as the filter list:
the dialog is unusable.

0.2.19 routes every file_types through _normalize_file_types():
str -> a 1-tuple, list/tuple -> passed through, None/empty -> the default,
anything else -> a diagnosable BridgeError.

Each test is a mutation check: revert the 0.2.19 fix in services/system.py
and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.bridge import BridgeError
from fasthtml_desktop.services import SystemService
from fasthtml_desktop.services.system import _normalize_file_types
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Ft"\nslug="ft"\nversion="1.0.0"\n'
        'identifier="com.x.ft"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakeWindow:
    def __init__(self):
        self.calls: list[dict] = []

    def create_file_dialog(self, **kwargs):
        self.calls.append(kwargs)
        return (str(Path("/tmp") / "a.png"),)


class _CancellingWindow(_FakeWindow):
    """A window whose native dialog is dismissed (pywebview's empty result)."""

    def create_file_dialog(self, **kwargs):
        self.calls.append(kwargs)
        return ()


def _svc(settings):
    window = _FakeWindow()
    return SystemService(settings, lambda: window), window


# --- with_status (0.2.113): the honest cancel signal ------------------------------------------

def test_default_shape_is_a_plain_list(settings):
    svc, _window = _svc(settings)
    out = svc.open_file_dialog()
    assert isinstance(out, list) and out[0]["path"].endswith("a.png"), out


def test_with_status_reports_cancelled_false_on_a_pick(settings):
    svc, _window = _svc(settings)
    out = svc.open_file_dialog(with_status=True)
    assert out == {"cancelled": False,
                   "files": [{"filename": "a.png", "ext": ".png",
                              "dir": str(Path("/tmp")), "path": str(Path("/tmp") / "a.png")}]}, out


def test_with_status_reports_cancelled_true_when_dismissed(settings):
    """An empty native result means the user dismissed the dialog."""
    window = _CancellingWindow()
    svc = SystemService(settings, lambda: window)
    out = svc.open_file_dialog(with_status=True)
    assert out == {"cancelled": True, "files": []}, out
    # ...and the default shape stays a plain empty list for the alias.
    assert svc.open_file_dialog() == []


def test_traversal_is_refused_for_both_shapes(settings):
    svc, _window = _svc(settings)
    for kwargs in ({"with_status": True}, {}):
        with pytest.raises(BridgeError):
            svc.open_file_dialog(directory="../outside", **kwargs)


def test_status_filter_arguments_still_validate(settings):
    svc, _window = _svc(settings)
    with pytest.raises(BridgeError):
        svc.open_file_dialog(file_types=42, with_status=True)


# --- _normalize_file_types unit contract -------------------------------------

def test_normalize_wraps_string_in_single_tuple():
    out = _normalize_file_types("Images (*.png;*.jpg)")
    assert out == ("Images (*.png;*.jpg)",), out


def test_normalize_passes_list_and_tuple_through():
    lst = ["Images (*.png)", "Docs (*.pdf)"]
    assert _normalize_file_types(lst) == ("Images (*.png)", "Docs (*.pdf)")
    assert _normalize_file_types(lst) == tuple(lst)


def test_normalize_none_and_empty_default():
    for empty in (None, "", [], ()):
        assert _normalize_file_types(empty) == ("All files (*.*)",)


def test_normalize_drops_empty_entries_from_list():
    out = _normalize_file_types(["", "Images (*.png)", None])
    assert out == ("Images (*.png)",), out


def test_normalize_rejects_other_types():
    for bad in (42, {"a": 1}, {"a"}):
        with pytest.raises(BridgeError, match="file_types"):
            _normalize_file_types(bad)


# --- end-to-end through the dialog methods -----------------------------------

def test_open_file_dialog_string_filter_reaches_native(settings):
    """The core regression: a string filter must arrive as ONE entry, not 21."""
    svc, window = _svc(settings)
    svc.open_file_dialog(file_types="Images (*.png;*.jpg)")
    assert window.calls[-1]["file_types"] == ("Images (*.png;*.jpg)",), \
        window.calls[-1]["file_types"]


def test_save_file_dialog_string_filter_reaches_native(settings):
    svc, window = _svc(settings)
    svc.save_file_dialog(file_types="Docs (*.pdf)")
    assert window.calls[-1]["file_types"] == ("Docs (*.pdf)",), \
        window.calls[-1]["file_types"]


def test_open_file_dialog_list_filter_unchanged(settings):
    """A proper list still reaches the native dialog as a tuple (regression)."""
    svc, window = _svc(settings)
    svc.open_file_dialog(file_types=["Images (*.png)", "Docs (*.pdf)"])
    assert window.calls[-1]["file_types"] == ("Images (*.png)", "Docs (*.pdf)"), \
        window.calls[-1]["file_types"]


def test_open_file_dialog_default_filter(settings):
    """No file_types keeps the default filter (regression)."""
    svc, window = _svc(settings)
    svc.open_file_dialog()
    assert window.calls[-1]["file_types"] == ("All files (*.*)",)


def test_open_file_dialog_rejects_bad_file_types(settings):
    svc, window = _svc(settings)
    with pytest.raises(BridgeError, match="file_types"):
        svc.open_file_dialog(file_types=42)
    assert not window.calls, "no dialog must open for an invalid filter"