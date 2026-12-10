"""0.2.22 — the launcher / remove / probe entry APIs must validate the name too.

0.2.2 hardened create_entry's `name`, but its sibling entry APIs were still
unguarded (found while auditing the launcher API):

  - launcher_path / create_launcher built `~/.local/bin/<name>-open`, so
    `"../../evil"` escaped the bin dir and create_launcher then WROTE AN
    EXECUTABLE (chmod +x) at an arbitrary path;
  - remove_entry / remove_launcher derived delete paths from `name`, so
    `"../../victim"` became an ARBITRARY-FILE UNLINK;
  - entry_exists probed a path built from `name`, so a traversal value could
    test for a file outside the entry directory.

0.2.22 extracts the 0.2.2 check into _validate_entry_name() and routes every
function that takes a `name` through it: create_entry, remove_entry,
entry_exists, launcher_name, launcher_path, create_launcher, remove_launcher.
Legal display names ("My App") keep working.

Each test is a mutation check: revert the 0.2.22 fix in desktop/entries.py and
this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.desktop import entries


@pytest.fixture(autouse=True)
def posix(monkeypatch):
    """Freeze the platform so the POSIX launcher path is exercised on any host."""
    class _P:
        @staticmethod
        def system():
            return "Linux"
    monkeypatch.setattr(entries, "platform", _P)


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Redirect every home-relative entry directory into tmp_path."""
    monkeypatch.setattr(entries, "_launcher_dir", lambda: tmp_path / "bin")
    monkeypatch.setattr(entries, "_linux_apps_dir", lambda: tmp_path / "apps")
    monkeypatch.setattr(entries, "_linux_icons_dir", lambda: tmp_path / "icons")
    return tmp_path


@pytest.mark.parametrize("bad", ["../evil", "..", "../../x", "a/../../b", "x\0y", "a\nb", ""])
def test_create_launcher_rejects_traversal_name(sandbox, bad):
    """A traversal name must not even reach the filesystem."""
    with pytest.raises(ValueError):
        entries.create_launcher(bad, "/usr/bin/app")
    assert not (sandbox / "bin").exists() or not any((sandbox / "bin").iterdir()), \
        "create_launcher must not write for a bad name"


def test_create_launcher_stays_inside_bin(sandbox):
    """A legal launcher lands inside the (sandboxed) bin dir, executable."""
    p = entries.create_launcher("My App", "/usr/bin/app --flag")
    assert p.parent == sandbox / "bin"
    assert p.name == "my-app-open"
    assert "exec /usr/bin/app --flag" in p.read_text(encoding="utf-8")
    import sys as _sys
    if _sys.platform != "win32":
        assert p.stat().st_mode & 0o111


@pytest.mark.parametrize("bad", ["../victim", "..", "../../v", "a\x00b"])
def test_remove_entry_rejects_traversal_name(sandbox, bad):
    """A traversal name must not unlink anything (arbitrary-file delete)."""
    victim = sandbox / "do-not-touch.txt"
    victim.write_text("keep me", encoding="utf-8")
    with pytest.raises(ValueError):
        entries.remove_entry(bad)
    assert victim.exists(), f"remove_entry({bad!r}) touched a file outside the entry dir"


def test_remove_launcher_rejects_traversal_name(sandbox):
    victim = sandbox / "do-not-touch.txt"
    victim.write_text("keep me", encoding="utf-8")
    with pytest.raises(ValueError):
        entries.remove_launcher("../../do-not-touch")
    assert victim.exists(), "remove_launcher escaped the bin dir"


def test_entry_exists_rejects_traversal_name(sandbox):
    with pytest.raises(ValueError):
        entries.entry_exists("../somewhere")
    with pytest.raises(ValueError):
        entries.launcher_path("../x")


def test_launcher_name_rejects_traversal(sandbox):
    with pytest.raises(ValueError):
        entries.launcher_name("../../evil")


def test_legal_name_flows_through_entry_exists(sandbox):
    """A legal name keeps working on every entry API (regression guard)."""
    assert entries.launcher_name("My App") == "my-app-open"
    assert entries.launcher_path("My App").name == "my-app-open"
    assert entries.entry_exists("My App") is False
    entries.create_entry("My App", "/usr/bin/app")
    assert entries.entry_exists("My App") is True
    # remove_entry removes BOTH the .desktop and the companion launcher.
    p = entries.create_launcher("My App", "/usr/bin/app")
    assert entries.remove_entry("My App") is True
    assert not p.exists()
    assert entries.entry_exists("My App") is False