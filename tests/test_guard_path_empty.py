"""0.2.4 — guard_path empty/None/whitespace handling.

0.2.3 and earlier, guard_path(wt, None) raised TypeError (unguarded crash
that surfaces as INTERNAL_ERROR at the MCP bridge), and guard_path(wt, "  ")
silently resolved to the worktree root without a clean contract. 0.2.4
normalizes empty/whitespace/None to the worktree root, matching the
`path or "."` pattern the calling tools (list_files, search_files) already
use.

Each test is a mutation check: revert the 0.2.4 fix in mcp_tools/_paths.py
and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.mcp_tools._paths import guard_path


@pytest.fixture
def worktree(tmp_path):
    wt = tmp_path / "worktree"
    wt.mkdir()
    (wt / "file.txt").write_text("hello", encoding="utf-8")
    return wt


def test_guard_path_none_returns_worktree_root(worktree):
    """None must resolve to the worktree root, not raise TypeError."""
    p = guard_path(worktree, None)
    assert p == worktree.resolve()


def test_guard_path_empty_string_returns_worktree_root(worktree):
    p = guard_path(worktree, "")
    assert p == worktree.resolve()


def test_guard_path_whitespace_returns_worktree_root(worktree):
    p = guard_path(worktree, "   ")
    assert p == worktree.resolve()


def test_guard_path_dot_returns_worktree_root(worktree):
    """Explicit '.' keeps working (regression)."""
    p = guard_path(worktree, ".")
    assert p == worktree.resolve()


def test_guard_path_traversal_still_rejected(worktree):
    """.. escape still raises ValueError (regression guard)."""
    with pytest.raises(ValueError, match="traversal"):
        guard_path(worktree, "../../etc/passwd")


def test_guard_path_legal_relative_still_works(worktree):
    """A normal relative path still resolves inside the worktree (regression)."""
    p = guard_path(worktree, "file.txt")
    assert p == worktree.resolve() / "file.txt"
