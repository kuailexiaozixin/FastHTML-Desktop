"""Docs accuracy contract (Prove-It: user's pip install failed).

The README previously said `pip install fasthtml_desktop`, but the package was
NEVER published to PyPI (verified: pip index / pip install both 'No matching
distribution found'; no GitHub releases). This pins truthful install docs:
source install only, with an explicit 'not on PyPI' note.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_readme_has_no_false_pypi_install_command():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    # A bare `pip install fasthtml_desktop` / `fasthtml-desktop` (no source, no
    # -e, no git+) would fail because nothing is published to PyPI.
    import re
    bad = re.findall(r"^\s*pip install (?:fasthtml[_-]desktop)(?:\s|$)", readme, re.M)
    assert not bad, f"README has unpublishable PyPI install commands: {bad}"


def test_readme_states_not_published_and_source_install():
    readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()
    assert "not published" in readme or "未发布" in readme
    assert "pip install -e ." in readme or "pip install -e" in readme


def test_no_source_file_claims_false_pypi_install():
    offenders = []
    for p in (ROOT / "src").rglob("*.py"):
        if "pip install fasthtml_desktop[" in p.read_text(encoding="utf-8"):
            offenders.append(p.name)
    assert not offenders, offenders


def test_readme_api_example_matches_real_contract():
    """README's @api_method example must be module-level and namespaced."""
    txt = (ROOT / "README.md").read_text(encoding="utf-8")
    assert '@api_method("user.greet")' in txt, "README must show a namespaced RPC name"
    assert "window.pywebview.api.call" not in txt, "README must use forge.call() bridge"
    # A bare `@api_method("greet")` (no namespace) is rejected at runtime.
    assert '@api_method("greet")' not in txt
