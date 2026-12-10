"""0.2.18 — git_commit must validate the message BEFORE staging.

Before 0.2.18, git_commit ran `git add -A` first and only then
`git commit -m <message>`. A call with an empty / non-string message staged
the whole worktree and then failed the commit — leaving a dirty index as a
side effect of invalid input. A non-string message also reached subprocess as
an argv element and raised TypeError instead of a diagnosable error string.

0.2.18 rejects an empty / non-string message up front and never touches the
index. A valid message still stages and commits exactly as before.

Each test is a mutation check: revert the 0.2.18 fix in mcp_tools/git.py and
this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.mcp_tools import git


def _recorder():
    """A fake _run that records every git invocation in order."""
    calls: list[tuple[str, ...]] = []

    def _run(worktree, *args, timeout=30):
        calls.append(tuple(args))
        if args[:2] == ("add", "-A"):
            return "", "", 0
        if args[:1] == ("commit",):
            return "[main abc] ok\n", "", 0
        return "", "", 0

    return calls, _run


def test_commit_rejects_empty_message(monkeypatch):
    calls, fake = _recorder()
    monkeypatch.setattr(git, "_run", fake)
    out = git.git_commit("/tmp/wt", "   ")
    assert out.startswith("Error: commit message must be a non-empty string"), out
    assert calls == [], f"no git command must run for an empty message, got {calls}"


def test_commit_rejects_blank_string(monkeypatch):
    calls, fake = _recorder()
    monkeypatch.setattr(git, "_run", fake)
    out = git.git_commit("/tmp/wt", "")
    assert out.startswith("Error:"), out
    assert calls == [], calls


def test_commit_rejects_non_string_message(monkeypatch):
    """A non-string message must not reach subprocess as an argv element."""
    calls, fake = _recorder()
    monkeypatch.setattr(git, "_run", fake)
    for bad in (None, 42, {"m": "x"}, ["fix"]):
        out = git.git_commit("/tmp/wt", bad)
        assert out.startswith("Error:"), out
        assert calls == [], f"bad message {bad!r} still ran git: {calls}"
        calls.clear()


def test_commit_valid_message_stages_then_commits(monkeypatch):
    """A valid message stages first, then commits — the 0.2.0 order preserved."""
    calls, fake = _recorder()
    monkeypatch.setattr(git, "_run", fake)
    out = git.git_commit("/tmp/wt", "fix the thing")
    assert "ok" in out, out
    assert calls[0] == ("add", "-A"), calls
    assert calls[1] == ("commit", "-m", "fix the thing"), calls


def test_commit_nothing_to_commit_message(monkeypatch):
    """The 'nothing to commit' branch still maps to a friendly message."""
    calls, fake = _recorder()
    def _nothing(wt, *args, timeout=30):
        if args[:2] == ("add", "-A"):
            return "", "", 0
        return "nothing to commit\n", "", 1
    monkeypatch.setattr(git, "_run", _nothing)
    out = git.git_commit("/tmp/wt", "x")
    assert "Nothing to commit" in out, out