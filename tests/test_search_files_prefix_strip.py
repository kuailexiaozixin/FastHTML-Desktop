"""0.2.13 — search_files must strip the worktree prefix only at line START.

Before 0.2.13, search_files rewrote the ripgrep output with
`result.stdout.replace(wt_prefix, "")` — a *global* replace. Any line whose
CONTENT happened to contain the absolute worktree path (e.g. a log line
printing a sibling file's absolute path, or a stack trace with a full path)
had that occurrence deleted too, silently corrupting the agent's search
result. 0.2.13 strips the prefix only when it is the leading run of a line
(the rg `<file>:<line>:<match>` position column), and leaves content alone.

Each test is a mutation check: revert the 0.2.13 fix in
mcp_tools/filesystem.py and this file goes red.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from fasthtml_desktop.mcp_tools import filesystem


def _prefix(wt: Path) -> str:
    """The worktree prefix as filesystem.py computes it: resolved + os.sep."""
    return str(wt.resolve()) + os.sep


def _fake_rg(stdout: str, returncode: int = 0):
    """Monkeypatch subprocess.run so rg never actually runs."""
    def _run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, returncode, stdout=stdout, stderr="")
    return _run


def test_search_strips_leading_prefix_only(tmp_path, monkeypatch):
    wt = tmp_path / "wt"
    (wt / "src").mkdir(parents=True)
    prefix = _prefix(wt)

    # A line whose CONTENT mentions the absolute path of a sibling file.
    sibling = str(wt.resolve()) + os.sep + "src" + os.sep + "b.py"
    stdout = f"{prefix}src{os.sep}a.py:1:import b  # see {sibling}\n"
    monkeypatch.setattr(filesystem.subprocess, "run", _fake_rg(stdout))

    out = filesystem.search_files(str(wt), "import")
    # The match line survives; the embedded sibling path is NOT stripped.
    assert f"src{os.sep}a.py:1:import b  # see {sibling}" in out, out


def test_search_preserves_embedded_absolute_paths(tmp_path, monkeypatch):
    """A matched line containing the worktree path mid-line must survive verbatim."""
    wt = tmp_path / "wt"
    wt.mkdir(parents=True)
    prefix = _prefix(wt)
    inner = str(wt.resolve()) + os.sep + "other" + os.sep + "file.py"

    stdout = f"{prefix}main.py:5:log('{inner}')\n"
    monkeypatch.setattr(filesystem.subprocess, "run", _fake_rg(stdout))

    out = filesystem.search_files(str(wt), "log")
    # The whole match content must be intact.
    assert inner in out, f"embedded path was stripped: {out!r}"
    assert out.strip() == f"main.py:5:log('{inner}')", out


def test_search_normal_lines_still_relative(tmp_path, monkeypatch):
    """Ordinary match lines still get their leading prefix stripped (regression)."""
    wt = tmp_path / "wt"
    wt.mkdir(parents=True)
    prefix = _prefix(wt)
    stdout = f"{prefix}a.py:1:hello\n{prefix}b.py:2:hello\n"
    monkeypatch.setattr(filesystem.subprocess, "run", _fake_rg(stdout))

    out = filesystem.search_files(str(wt), "hello")
    assert out.splitlines() == ["a.py:1:hello", "b.py:2:hello"], out


def test_search_truncation_still_works(tmp_path, monkeypatch):
    """The 200-line truncation guard survives the per-line rewrite (regression)."""
    wt = tmp_path / "wt"
    wt.mkdir(parents=True)
    prefix = _prefix(wt)
    stdout = "\n".join(f"{prefix}f{i}.py:1:x" for i in range(250)) + "\n"
    monkeypatch.setattr(filesystem.subprocess, "run", _fake_rg(stdout))

    out = filesystem.search_files(str(wt), "x")
    assert "50 more lines" in out, out
    assert "f199.py:1:x" in out and "f200.py:1:x" not in out, out