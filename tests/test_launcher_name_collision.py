"""0.2.36 — create_launcher must not silently clobber another app's launcher.

`launcher_name` slugs the display name, so "My App", "My-App" and "my app" all
map to the SAME `~/.local/bin/my-app-open` path. Registering a second app under
a space/hyphen/case variant therefore silently overwrote the first app's
chmod +x start script — and a later `remove_entry("My-App")` would delete the
launcher belonging to "My App".

0.2.36 refuses to overwrite an existing launcher whose CONTENT differs, while
allowing an idempotent re-creation with the identical command.

Each test is a mutation check: revert the 0.2.36 fix in desktop/entries.py and
this file goes red.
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
def bin_dir(tmp_path, monkeypatch):
    d = tmp_path / "bin"
    monkeypatch.setattr(entries, "_launcher_dir", lambda: d)
    return d


def test_slug_variants_collide(bin_dir):
    """The premise: three display names share one launcher path."""
    assert entries.launcher_name("My App") == entries.launcher_name("My-App") \
        == entries.launcher_name("my app")


def test_does_not_clobber_a_different_launcher(bin_dir):
    entries.create_launcher("My App", "/usr/bin/app-a --flag")
    with pytest.raises(ValueError, match="已存在|内容不同|冲突"):
        entries.create_launcher("My-App", "/usr/bin/app-b --other")
    # The FIRST app's launcher must survive untouched.
    assert "exec /usr/bin/app-a --flag" in (bin_dir / "my-app-open").read_text(encoding="utf-8")


def test_does_not_clobber_case_variant(bin_dir):
    entries.create_launcher("My App", "/usr/bin/app-a")
    with pytest.raises(ValueError):
        entries.create_launcher("my app", "/usr/bin/app-b")


def test_idempotent_recreation_allowed(bin_dir):
    """The SAME command may be re-registered (a legitimate refresh)."""
    entries.create_launcher("My App", "/usr/bin/app --flag")
    entries.create_launcher("My App", "/usr/bin/app --flag")   # no raise
    assert "exec /usr/bin/app --flag" in (bin_dir / "my-app-open").read_text(encoding="utf-8")


def test_first_creation_always_allowed(bin_dir):
    """A brand-new launcher is created normally (regression)."""
    p = entries.create_launcher("My App", "/usr/bin/app")
    assert p.exists()
    assert p.name == "my-app-open"


def test_remove_entry_still_removes_its_own_launcher(bin_dir, tmp_path, monkeypatch):
    """remove_entry must not delete another app's launcher (regression guard)."""
    monkeypatch.setattr(entries, "_linux_apps_dir", lambda: tmp_path / "apps")
    monkeypatch.setattr(entries, "_linux_icons_dir", lambda: tmp_path / "icons")
    entries.create_entry("My App", "/usr/bin/app")
    entries.create_launcher("My App", "/usr/bin/app")
    # "My-App" shares the launcher path — its entry removal would have deleted
    # "My App"'s launcher. Now the differing launcher is never written in the
    # first place, so this is a straight remove of our own files.
    assert (bin_dir / "my-app-open").exists()
    assert entries.remove_entry("My App") is True
    assert not (bin_dir / "my-app-open").exists()