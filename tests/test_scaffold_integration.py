"""Prove-It: forge new scaffold + create_application integration was BROKEN.

The template api/api.py wrapped @api_method in `class Api:`, but runtime's
create_application passes the imported MODULE to Bridge.register_api(), which
only scans top-level callable members for __forge_api_method__. A class-wrapped
method is not a top-level member -> zero methods registered -> ValueError.
PPX upstream registers module-level @api_method functions. Fix template to match.
"""
from pathlib import Path

import pytest

from fasthtml_desktop.commands.new import run as new_project
from fasthtml_desktop.settings import Settings
from fasthtml_desktop import create_application


@pytest.fixture
def project(tmp_path):
    return new_project("Integration App", str(tmp_path))


def test_scaffold_business_module_registers_via_create_application(project, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(project.parent))
    settings = Settings.load(project / "forge.toml")
    app = create_application(settings)
    # The business RPC from api/api.py must be registered and callable.
    assert "user.greet" in app.bridge.methods
    out = app.bridge.call("user.greet", {"name": "QA"})
    assert out["ok"] is True and "QA" in out["data"]["message"]


def test_scaffold_api_module_uses_module_level_api_method(project):
    code = (project / "api" / "api.py").read_text(encoding="utf-8")
    # Module-level @api_method def, not class-wrapped (PPX contract).
    assert "class Api" not in code
    assert "@api_method(\"user.greet\")" in code
    assert "def greet(" in code
