"""0.2.3 — `forge new` name validation gaps.

0.2.2 tightened create_entry(name) against traversal/control chars, but the
CLI's `forge new` command (commands/new.py) had two looser gaps:
  1. the allow-list regex `[A-Za-z][A-Za-z0-9 _-]*` permits trailing space /
     trailing hyphen, and
  2. it allows any ASCII letter but not the 512-char practical filename
     ceiling — a very long name can still create a directory whose name the
     OS later rejects or that breaks installer/entry derivation.

0.2.3 adds:
  - no leading/trailing whitespace and no trailing hyphen (the slug already
    strips trailing `-`; the display name should not carry it either),
  - a 64-char display-name cap (well under any OS limit, still generous),
  - internal consecutive-whitespace collapsing is NOT done silently —
    instead, the name must already be a valid single-token (the allow-list
    permits one internal space, which is the only legitimate case; two or
    more consecutive spaces are rejected).
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.commands.new import run as run_new


@pytest.fixture
def template_root(tmp_path, monkeypatch):
    """Point the command at a scratch template so no real files are touched."""
    tpl = tmp_path / "templates" / "basic"
    tpl.mkdir(parents=True)
    (tpl / "main.py").write_text("APP={{APP_NAME}} SLUG={{APP_SLUG}}\n", encoding="utf-8")
    import fasthtml_desktop.commands.new as newmod
    monkeypatch.setattr(newmod, "_TEMPLATE", tpl)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_new_rejects_trailing_space(template_root):
    with pytest.raises(ValueError):
        run_new("My App ", None)


def test_new_rejects_trailing_hyphen(template_root):
    with pytest.raises(ValueError):
        run_new("my-app-", None)


def test_new_rejects_leading_space(template_root):
    with pytest.raises(ValueError):
        run_new(" My App", None)


def test_new_rejects_consecutive_spaces(template_root):
    with pytest.raises(ValueError):
        run_new("My  App", None)


def test_new_rejects_overlong_name(template_root):
    with pytest.raises(ValueError):
        run_new("A" * 65, None)


def test_new_accepts_valid_name(template_root):
    target = run_new("My App", None)
    assert target.exists()
    assert target.name == "my-app"
    main = (target / "main.py").read_text(encoding="utf-8")
    assert "APP=My App SLUG=my-app" in main
