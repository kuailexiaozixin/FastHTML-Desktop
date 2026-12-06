"""New-project scaffold contract (Prove-It: template path bug)."""

import pytest

from fasthtml_desktop.commands.new import run as new_project


def test_scaffold_creates_project_from_template(tmp_path):
    target = new_project("Demo App", str(tmp_path))
    assert target.exists()
    assert (target / "forge.toml").exists()
    assert (target / "api" / "api.py").exists()
    assert (target / "src" / "app.py").exists()


def test_scaffold_replaces_placeholders(tmp_path):
    target = new_project("Demo App", str(tmp_path))
    assert "Demo App" in (target / "forge.toml").read_text(encoding="utf-8")
    assert "{{APP_NAME}}" not in (target / "forge.toml").read_text(encoding="utf-8")
    assert "demo-app" in (target / "pyproject.toml").read_text(encoding="utf-8")


def test_scaffold_rejects_existing_dir(tmp_path):
    new_project("Demo", str(tmp_path))
    with pytest.raises(FileExistsError):
        new_project("Demo", str(tmp_path))


def test_scaffold_rejects_invalid_name(tmp_path):
    with pytest.raises(ValueError):
        new_project("123bad", str(tmp_path))
