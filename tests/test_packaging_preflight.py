"""0.2.139 — a packaging preflight that finds runtime-hidden modules.

PyInstaller's static analysis cannot see a function-level import. A plain
``import fasthtml_desktop`` smoke can still stay green while the frozen app
later hits ModuleNotFoundError (or a Windows-only toast path that silently
no-ops). This pins a *diagnostic* preflight over the packaged tree: it names
the module roots that MUST be declared as hidden imports, without importing
them.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.pkg.preflight import collect_hidden_imports
from fasthtml_desktop.settings import Settings


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="PF"\nslug="pf"\nversion="1.0.0"\n'
        'identifier="com.x.pf"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def test_collect_hidden_imports_includes_business_modules(project):
    mods = collect_hidden_imports(project.project_root, project)
    core = {"fasthtml", "fastapi", "uvicorn", "pywebview", "pydantic",
            "packaging"}
    selected = {"api.api"} if project.python.modules else set()
    assert selected <= set(mods), (selected, mods)
    assert core <= set(mods), (core - set(mods), mods)


def test_collect_hidden_imports_flags_optional_extras_when_declared(project, tmp_path):
    src = tmp_path / "app_uses_extras.py"
    src.write_text(
        "from pynput import keyboard\n"
        "from pystray import MenuItem\n"
        "from cryptography.hazmat.primitives.asymmetric.ed25519 import PrivateKey\n",
        encoding="utf-8",
    )
    mods = collect_hidden_imports(project.project_root, project, extra_files=[src])
    assert "pynput" in mods, mods
    assert "pystray" in mods, mods
    assert "cryptography" in mods, mods


def test_collect_hidden_imports_rejects_duplicates_and_sorts(project, tmp_path):
    src = tmp_path / "app_uses_extras.py"
    src.write_text("import pynput\nimport pynput\n", encoding="utf-8")
    mods = collect_hidden_imports(project.project_root, project, extra_files=[src])
    assert len(mods) == len(set(mods)), mods
    assert list(mods) == sorted(mods), mods


def test_framework_lazy_optional_extras_are_included(project):
    """The framework itself imports these lazily — preflight must therefore
    include them even though a static entry import never touches them."""
    mods = set(collect_hidden_imports(project.project_root, project))
    assert {"pynput", "pystray", "cryptography"} <= mods, (
        {"pynput", "pystray", "cryptography"} - mods)


def test_collect_hidden_imports_reports_is_stable(project):
    assert collect_hidden_imports(project.project_root, project) == \
           collect_hidden_imports(project.project_root, project)