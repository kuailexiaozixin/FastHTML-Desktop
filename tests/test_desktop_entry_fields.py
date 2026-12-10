"""0.2.24 — the .desktop entry must reject newline-bearing fields.

A .desktop file is a line-based key=value format. 0.2.21 added the
single-line check to the Debian control file, but _create_linux still
interpolated three of its four values unvalidated:

  - Comment=<comment>   -> a newline injects a FAKE key line
                           (e.g. "\\nExec=/bin/evil" becomes its own key);
  - Categories=<cats>   -> a newline breaks category parsing;
  - Exec=<command>      -> a newline injects extra keys into the entry.

0.2.24 validates name / command / comment / categories (and
macOS Info.plist's Comment equivalent) as single-line text before the file is
written.

Each test is a mutation check: revert the 0.2.24 fix in desktop/entries.py
and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.desktop import entries


@pytest.fixture(autouse=True)
def posix(monkeypatch):
    class _P:
        @staticmethod
        def system():
            return "Linux"
    monkeypatch.setattr(entries, "platform", _P)


@pytest.fixture
def apps(tmp_path, monkeypatch):
    monkeypatch.setattr(entries, "_linux_apps_dir", lambda: tmp_path / "apps")
    monkeypatch.setattr(entries, "_linux_icons_dir", lambda: tmp_path / "icons")
    return tmp_path / "apps"


def test_comment_with_newline_rejected(apps):
    with pytest.raises(ValueError, match="单行|换行"):
        entries.create_entry("MyApp", "/usr/bin/app", comment="ok\nExec=/bin/evil")


def test_categories_with_newline_rejected(apps):
    with pytest.raises(ValueError, match="单行|换行"):
        entries.create_entry("MyApp", "/usr/bin/app", categories="Utility;\nX-Evil=1")


def test_command_with_newline_rejected(apps):
    with pytest.raises(ValueError, match="单行|换行"):
        entries.create_entry("MyApp", "/usr/bin/app\nExec=/bin/evil")


def test_valid_entry_still_written(apps):
    """A clean entry keeps working and contains exactly the expected keys."""
    p = entries.create_entry("My App", "/usr/bin/app %U",
                             comment="My comment", categories="Utility;")
    text = p.read_text(encoding="utf-8")
    assert "Name=My App" in text
    # % is escaped per the Desktop Entry spec.
    assert "Exec=/usr/bin/app %%U" in text
    assert "Comment=My comment" in text
    assert "Categories=Utility;" in text
    # Exactly the seven keys the entry declares — no injected extras.
    keys = [l.split("=", 1)[0] for l in text.splitlines() if "=" in l and not l.startswith("[")]
    assert keys == ["Type", "Name", "Exec", "Icon", "Comment", "Categories", "Terminal"], keys


def test_nul_in_comment_rejected(apps):
    with pytest.raises(ValueError, match="单行|换行"):
        entries.create_entry("MyApp", "/usr/bin/app", comment="bad\0comment")