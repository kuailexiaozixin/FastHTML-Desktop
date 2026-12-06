"""Import-layer guards — counterpart of wesktop tests/test_import.py + test_main.py.

- `import fasthtml_desktop` must stay cheap (no heavy optional machinery loaded).
- Every name in __all__ must resolve.
- Unknown attribute raises AttributeError.
- `python -m fasthtml_desktop` invokes the CLI; importing __main__ does not.
"""

import subprocess
import sys


def test_import_is_clean():
    import fasthtml_desktop  # noqa: F401


def test_import_does_not_load_optional_heavy_modules():
    code = (
        "import fasthtml_desktop, sys; "
        "heavy = [m for m in ('webview', 'fastmcp', 'fasthtml') if m in sys.modules]; "
        "assert not heavy, f'heavy modules imported eagerly: {heavy}'"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_all_public_names_resolve():
    import fasthtml_desktop
    for name in fasthtml_desktop.__all__:
        assert getattr(fasthtml_desktop, name) is not None, f"{name} did not resolve"


def test_unknown_attribute_raises():
    import fasthtml_desktop
    try:
        fasthtml_desktop.definitely_not_a_symbol
    except AttributeError as exc:
        assert "definitely_not_a_symbol" in str(exc)
    else:
        raise AssertionError("expected AttributeError")


def test_import_main_does_not_invoke_cli():
    result = subprocess.run(
        [sys.executable, "-c", "import fasthtml_desktop.__main__"],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == "", f"import invoked the CLI: {result.stdout!r}"


def test_run_module_invokes_cli():
    result = subprocess.run(
        [sys.executable, "-m", "fasthtml_desktop", "--version"],
        capture_output=True, text=True,
        env={**__import__("os").environ, "PYTHONPATH": str(__import__("pathlib").Path(__file__).resolve().parents[1] / "src")},
    )
    assert result.returncode == 0, result.stderr
    assert "FastHTML-Desktop" in result.stdout
