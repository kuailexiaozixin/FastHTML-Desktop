"""0.2.35 — git_log must tolerate the non-int `count` an agent actually sends.

Before 0.2.35, git_log clamped with `max(1, min(count, 100))`, which crashed
with a raw TypeError for exactly the inputs an MCP agent produces:
  - count="20"  (a JSON string)   -> TypeError: '<' not supported between 'int' and 'str'
  - count=None                    -> TypeError: '<' not supported between 'int' and 'NoneType'
and silently clamped `True` to 1 (bool is an int subclass, but a boolean is not
a count). 0.2.35 returns the tool's usual diagnosable "Error: ..." string for
non-numeric input, coerces the "20" / " 20 " / 20.0 shapes, and still clamps to
[1, 100].

Each test is a mutation check: revert the 0.2.35 fix in mcp_tools/git.py and
this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.mcp_tools import git


@pytest.fixture
def recorder(monkeypatch):
    """Capture the argv git_log actually runs."""
    seen = {}

    def _run(worktree, *args, timeout=30):
        seen["args"] = args
        return "[main abc] ok\n", "", 0
    monkeypatch.setattr(git, "_run", _run)
    return seen


# --- non-int shapes no longer crash ------------------------------------------

@pytest.mark.parametrize("bad", [None, "abc", "", "  ", {"n": 1}, [20], object()])
def test_non_numeric_count_returns_clean_error(bad, recorder):
    out = git.git_log("/tmp/wt", count=bad)
    assert out.startswith("Error: count must be an integer"), out
    assert "args" not in recorder, f"git must not run for a bad count, ran {recorder.get('args')}"


def test_bool_count_is_not_an_int(recorder):
    """A boolean is not a count — rejected rather than silently clamped to 1."""
    for bad in (True, False):
        out = git.git_log("/tmp/wt", count=bad)
        assert out.startswith("Error:"), out
    assert "args" not in recorder


# --- coercible shapes still work ----------------------------------------------

@pytest.mark.parametrize("value,expected_n", [
    (20, 20), ("20", 20), (" 20 ", 20), (20.0, 20),
    (0, 1), (-5, 1), (1, 1), (100, 100), (5000, 100), ("5000", 100),
])
def test_count_coercion_and_clamp(value, expected_n, recorder):
    out = git.git_log("/tmp/wt", count=value)
    assert "ok" in out, out
    assert recorder["args"] == ("log", "--oneline", f"-{expected_n}"), recorder["args"]


def test_default_count_unchanged(recorder):
    """The default count=20 is byte-identical (regression)."""
    out = git.git_log("/tmp/wt")
    assert "ok" in out
    assert recorder["args"] == ("log", "--oneline", "-20"), recorder["args"]