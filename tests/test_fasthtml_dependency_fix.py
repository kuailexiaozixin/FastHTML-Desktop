"""Fix the misdiagnosis: distribution name is python-fasthtml, import name fasthtml.
0.2.132: python-fasthtml is a CORE dependency (the framework is named for it
and the runtime contract pins its app as the default ASGI app); the old
``ui`` extra remains as an empty compatibility alias.

Previous review wrongly reported 'fasthtml NOT INSTALLED' because it queried
importlib.metadata.version('fasthtml'), but the PyPI distribution is
'python-fasthtml'. This pins both the declaration and the doctor collector.
"""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_python_fasthtml_is_a_core_dependency():
    """0.2.132: the namesake UI core is declared in [project] dependencies,
    not behind an extra — a plain `pip install fasthtml-desktop` must bring
    the FastHTML default app with it."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    declared = data["project"]["dependencies"]
    assert any(d.lower().startswith("python-fasthtml") for d in declared), \
        f"core dependencies must include 'python-fasthtml', got {declared}"


def test_ui_extra_remains_as_a_compatibility_alias():
    """Old `pip install fasthtml-desktop[ui]` scripts keep working (no-op)."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    extras = data["project"]["optional-dependencies"]
    assert extras.get("ui") == [], extras.get("ui")


def test_doctor_reports_fasthtml_installed_using_distribution_name():
    from fasthtml_desktop.commands.doctor import collect
    pkgs = collect()["packages"]
    # doctor must key on the import name but resolve via the distribution name.
    assert pkgs.get("fasthtml"), "doctor should report python-fasthtml as installed"


def test_runtime_import_name_unchanged():
    import fasthtml.common  # noqa: F401 — the import name stays 'fasthtml'
