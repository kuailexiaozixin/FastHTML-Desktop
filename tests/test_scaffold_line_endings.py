"""0.2.23 — `forge new` must not rewrite scaffold line endings.

Before 0.2.23, the template render in commands/new.py used
read_text(encoding="utf-8") / write_text(text, encoding="utf-8") with the
default `newline=None`. On Windows that translates `\\n` -> `\\r\\n` on every
write, so scaffolding the SAME template produced CRLF files on Windows and LF
files on Linux/macOS: non-reproducible scaffolds and a wall of spurious diffs
in any repo without a .gitattributes.

0.2.23 reads and writes with `newline=""` — no translation — so the bytes
round-trip exactly and only the {{APP_NAME}} / {{APP_SLUG}} placeholders
change.

Each test is a mutation check: revert the 0.2.23 fix in commands/new.py and
this file goes red.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

import fasthtml_desktop.commands.new as newmod


@pytest.fixture
def template(tmp_path, monkeypatch):
    tpl = tmp_path / "templates" / "basic"
    tpl.mkdir(parents=True)
    # An LF-only template file (the canonical repo convention).
    body = 'import os\nname = "{{APP_NAME}}"\nslug = "{{APP_SLUG}}"\n'
    (tpl / "main.py").write_bytes(body.encode("utf-8"))
    # A CRLF file (e.g. a template committed on Windows) must stay CRLF.
    (tpl / "win.py").write_bytes(b'x = 1\r\ny = "{{APP_NAME}}"\r\n')
    monkeypatch.setattr(newmod, "_TEMPLATE", tpl)
    monkeypatch.chdir(tmp_path)
    return tpl


def _scaffold():
    return newmod.run("My App", None)


def test_lf_file_keeps_lf(template):
    """An LF template file must stay LF (the 0.2.23 core case)."""
    target = _scaffold()
    raw = (target / "main.py").read_bytes()
    assert raw == b'import os\nname = "My App"\nslug = "my-app"\n', raw
    assert b"\r\n" not in raw, raw


def test_crlf_file_keeps_crlf(template):
    """A CRLF template file must stay CRLF — the round-trip is byte-exact."""
    target = _scaffold()
    raw = (target / "win.py").read_bytes()
    assert raw == b'x = 1\r\ny = "My App"\r\n', raw


def test_placeholders_are_replaced(template):
    """The placeholders themselves are still substituted (regression)."""
    target = _scaffold()
    assert (target / "main.py").read_text(encoding="utf-8").count("{{APP_NAME}}") == 0
    assert 'name = "My App"' in (target / "main.py").read_text(encoding="utf-8")
    assert 'slug = "my-app"' in (target / "main.py").read_text(encoding="utf-8")


def test_binary_file_not_corrupted(template):
    """A non-UTF-8 file is skipped entirely (its bytes are untouched)."""
    blob = bytes(range(256))
    (template / "logo.bin").write_bytes(blob)
    target = _scaffold()
    assert (target / "logo.bin").read_bytes() == blob


def test_scaffold_is_deterministic_for_same_bytes(template):
    """Two scaffolds from the same template produce identical bytes."""
    t1 = _scaffold()
    first = (t1 / "main.py").read_bytes()
    # Second run needs a different directory (the slug already exists).
    import fasthtml_desktop.commands.new as nm
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        import os as _os
        cwd = _os.getcwd()
        _os.chdir(td)
        try:
            nm.run("My App", None)
            second = (Path(td) / "my-app" / "main.py").read_bytes()
        finally:
            _os.chdir(cwd)
    assert first == second