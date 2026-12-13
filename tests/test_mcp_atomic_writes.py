"""0.2.145 — the MCP write/edit tools are atomic (no truncated files on crash).

The MCP tool surface (agent-facing) had the same non-atomic write the fs plugin
had before 0.2.144: write_file / edit_file wrote straight to the target, so a
crash mid-write left a truncated file where the old content was. This pins the
same tmp + fsync + os.replace discipline on that surface.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.mcp_tools import filesystem


@pytest.fixture
def wt(tmp_path):
    (tmp_path / "sub").mkdir()
    return tmp_path


def test_write_file_leaves_no_temp_residue(wt):
    filesystem.write_file(str(wt), "a.txt", "hello")
    residue = [p.name for p in wt.iterdir() if p.name.endswith(".part")]
    assert residue == [], residue
    assert (wt / "a.txt").read_text(encoding="utf-8") == "hello"


def test_edit_file_leaves_no_temp_residue(wt):
    (wt / "b.txt").write_text("old", encoding="utf-8")
    filesystem.edit_file(str(wt), "b.txt", "old", "new")
    residue = [p.name for p in wt.iterdir() if p.name.endswith(".part")]
    assert residue == [], residue
    assert (wt / "b.txt").read_text(encoding="utf-8") == "new"


def test_failed_replace_preserves_previous_content(wt, monkeypatch):
    """A crash at the last step must not truncate the target file."""
    import fasthtml_desktop.mcp_tools.filesystem as fs_mod

    target = wt / "keep.txt"
    target.write_text("OLD CONTENT", encoding="utf-8")

    def _boom(src, dst):
        raise OSError("disk on fire")

    monkeypatch.setattr(fs_mod.os, "replace", _boom)
    out = filesystem.write_file(str(wt), "keep.txt", "NEW")
    assert "Error" in out or "error" in out, out
    assert target.read_text(encoding="utf-8") == "OLD CONTENT", target.read_text(
        encoding="utf-8")
    residue = [p.name for p in wt.iterdir() if p.name.endswith(".part")]
    assert residue == [], residue


def test_failed_replace_on_edit_preserves_previous_content(wt, monkeypatch):
    import fasthtml_desktop.mcp_tools.filesystem as fs_mod

    target = wt / "keep2.txt"
    target.write_text("OLD", encoding="utf-8")
    monkeypatch.setattr(fs_mod.os, "replace", lambda s, d: (_ for _ in ()).throw(
        OSError("nope")))
    out = filesystem.edit_file(str(wt), "keep2.txt", "OLD", "NEW")
    assert "Error" in out or "error" in out, out
    assert target.read_text(encoding="utf-8") == "OLD"
    residue = [p.name for p in wt.iterdir() if p.name.endswith(".part")]
    assert residue == [], residue