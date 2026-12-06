"""Prove-It: forge new generated a forge.toml that Settings.load REJECTED.

test_new.py only checked files existed and placeholders were replaced — it never
loaded the generated config, so a broken template passed as green. This pins
that a scaffolded project is actually usable end-to-end.
"""
import sys

import pytest

from fasthtml_desktop.commands.new import run as new_project
from fasthtml_desktop.settings import Settings, SettingsError


@pytest.fixture
def project(tmp_path):
    return new_project("Demo App", str(tmp_path))


def test_generated_config_loads(project):
    # This FAILED before: template had no [project] header -> SettingsError.
    cfg = Settings.load(project / "forge.toml")
    assert cfg.project.name == "Demo App"
    assert cfg.project.slug == "demo-app"
    assert cfg.python.modules == ("api.api",)


def test_generated_app_py_importable(project, monkeypatch):
    import importlib.util
    import sys
    monkeypatch.syspath_prepend(str(project))
    monkeypatch.syspath_prepend(str(project / "src"))
    spec = importlib.util.spec_from_file_location("generated_app", project / "src" / "app.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # must not raise
    assert hasattr(mod, "rt") or hasattr(mod, "app")


def test_generated_project_modules_importable(project, monkeypatch):
    # forge.toml declares python.modules = ["api.api"], runtime imports it.
    # The template uses module-level @api_method functions (PPX register contract),
    # so assert the decorated function, not a class.
    import importlib
    monkeypatch.syspath_prepend(str(project))
    for key in [k for k in sys.modules if k == "api" or k.startswith("api.")]:
        del sys.modules[key]
    mod = importlib.import_module("api.api")
    assert callable(mod.greet)
    assert getattr(mod.greet, "__forge_api_method__", None) == "user.greet"
