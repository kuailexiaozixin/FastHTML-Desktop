"""Dependency declaration contract — found during dependency review.

Two real defects were found:
  1. sdui.py imports pydantic at runtime but pyproject.toml never declared it
     (it worked only via fastapi's transitive dependency).
  2. sdui.py's module docstring still shows `from wesktop.sdui import ...` —
     a stale upstream example that should point at this framework.
These tests pin the fixes so they cannot regress.
"""

from pathlib import Path

import tomllib


ROOT = Path(__file__).resolve().parents[1]


def _pyproject():
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_pydantic_is_declared_runtime_dependency():
    deps = _pyproject()["project"]["dependencies"]
    assert any(d.startswith("pydantic") for d in deps), \
        "sdui.py imports pydantic; it must be a declared runtime dependency"


def test_no_stale_wesktop_import_in_runtime_code():
    """Runtime source must not reference the old `wesktop` package."""
    offenders = []
    for path in (ROOT / "src" / "fasthtml_desktop").rglob("*.py"):
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            # Real import statements only; attribution comments/docstrings that
            # say "vendored from wesktop" are legitimate provenance notices.
            if (stripped.startswith("from wesktop") or stripped.startswith("import wesktop")) \
                    and not stripped.startswith("#"):
                offenders.append(f"{path.name}:{i}: {stripped}")
    assert not offenders, "stale wesktop imports: " + "; ".join(offenders)


def test_all_declared_core_deps_importable():
    import importlib
    mapping = {
        "fastapi": "fastapi", "uvicorn": "uvicorn",
        "pywebview": "webview", "packaging": "packaging", "pydantic": "pydantic",
    }
    for dist, module in mapping.items():
        importlib.import_module(module)
