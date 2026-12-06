"""Fix the misdiagnosis: distribution name is python-fasthtml, import name fasthtml.

Previous review wrongly reported 'fasthtml NOT INSTALLED' because it queried
importlib.metadata.version('fasthtml'), but the PyPI distribution is
'python-fasthtml'. This pins both the declaration and the doctor collector.
"""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_ui_extra_declares_python_fasthtml_distribution():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    extras = data["project"]["optional-dependencies"]
    declared = extras["ui"] + extras["all"]
    assert any(d.lower().startswith("python-fasthtml") for d in declared), \
        f"ui/all extras must pip-install 'python-fasthtml', got {declared}"


def test_doctor_reports_fasthtml_installed_using_distribution_name():
    from fasthtml_desktop.commands.doctor import collect
    pkgs = collect()["packages"]
    # doctor must key on the import name but resolve via the distribution name.
    assert pkgs.get("fasthtml"), "doctor should report python-fasthtml as installed"


def test_runtime_import_name_unchanged():
    import fasthtml.common  # noqa: F401 — the import name stays 'fasthtml'
