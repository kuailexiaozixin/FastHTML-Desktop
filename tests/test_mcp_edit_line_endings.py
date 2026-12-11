"""0.2.37 — the MCP write/edit tools must not rewrite line endings.

Before 0.2.37, write_file / edit_file used read_text()/write_text() with the
default `newline=None`. On Windows that means the read translates \\r\\n -> \\n
and the write translates \\n -> \\r\\n, so:

  - edit_file on an LF file rewrote EVERY newline to CRLF (probe-verified: a
    one-line replacement turned 3 LF into 3 CRLF), i.e. the whole file shows as
    changed in a diff for a single-line edit;
  - a mixed-line-ending file was normalised to CRLF, silently discarding the
    author's mixed convention.

This is the same defect class 0.2.23 fixed in `forge new`, but here it burns the
agent on every edit. 0.2.37 reads and writes with `newline=""` so the bytes
round-trip exactly and only the replaced text changes.

Each test is a mutation check: revert the 0.2.37 fix in
mcp_tools/filesystem.py and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.mcp_tools import filesystem


@pytest.fixture
def wt(tmp_path):
    (tmp_path / "sub").mkdir()
    return tmp_path


def test_edit_file_keeps_lf_endings(wt):
    """An LF file must stay LF after a single-line edit (the core case)."""
    f = wt / "a.py"
    f.write_bytes(b"import os\nx = 1\ny = 2\n")
    out = filesystem.edit_file(str(wt), "a.py", "x = 1", "x = 42")
    assert out == "Replaced text in a.py", out
    assert f.read_bytes() == b"import os\nx = 42\ny = 2\n", f.read_bytes()


def test_edit_file_keeps_crlf_endings(wt):
    """A CRLF file must stay CRLF (byte-exact round-trip)."""
    f = wt / "b.py"
    f.write_bytes(b"import os\r\nx = 1\r\ny = 2\r\n")
    filesystem.edit_file(str(wt), "b.py", "x = 1", "x = 42")
    assert f.read_bytes() == b"import os\r\nx = 42\r\ny = 2\r\n", f.read_bytes()


def test_edit_file_keeps_mixed_endings(wt):
    """A mixed-ending file keeps its per-line endings — no normalisation."""
    f = wt / "c.py"
    f.write_bytes(b"a = 1\r\nb = 2\nc = 3\r\n")
    filesystem.edit_file(str(wt), "c.py", "b = 2", "b = 22")
    assert f.read_bytes() == b"a = 1\r\nb = 22\nc = 3\r\n", f.read_bytes()


def test_write_file_bytes_exact(wt):
    """write_file writes exactly the given bytes (no translation)."""
    filesystem.write_file(str(wt), "d.py", "import os\nx = 1\n")
    assert (wt / "d.py").read_bytes() == b"import os\nx = 1\n"


def test_edit_file_unicode_roundtrip(wt):
    """A UTF-8 payload survives the newline="" round-trip unchanged."""
    f = wt / "u.txt"
    f.write_bytes("你好\n世界\n".encode("utf-8"))
    filesystem.edit_file(str(wt), "u.txt", "你好", "再见")
    assert f.read_bytes() == "再见\n世界\n".encode("utf-8")


def test_edit_file_multiple_occurrences_reported(wt):
    """The 'found N total' diagnostic is unchanged (regression)."""
    f = wt / "m.txt"
    f.write_bytes(b"x\nx\nx\n")
    out = filesystem.edit_file(str(wt), "m.txt", "x", "y")
    assert "found 3 total" in out, out
    assert f.read_bytes() == b"y\nx\nx\n"