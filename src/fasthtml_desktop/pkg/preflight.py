"""Packaging preflight (0.2.139 — pyinstaller skill rule #5).

PyInstaller sees only static imports. A function-level import inside
``plugins/*.py`` (or one that depends on an optional extra) is invisible to
the analyzer: the package builds, a naive entry import still succeeds, and
the frozen app fails at runtime — the exact "naive smoke test passes falsely"
trap the packaging skill warns about.

This module turns that into a *static* preflight:

* it scans project source and extra files for ``import`` / ``from ... import``
  statements **without importing them**;
* it returns a deduplicated, sorted list of module roots that should be
  declared as hidden imports (with the collected business modules first
  conceptually — the returned list itself is alphabetical because it is also
  compared byte-for-byte by tests);
* it NEVER throws on an unparsable file: a syntax error stays a packaging
  error for the build, not a preflight crash.

Whoever consumes this can pass it straight to
``SpecContext(hidden=...)`` or emit a pre-build warning.
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional

#: Module roots that are known runtime dependencies. They are listed here so
#: a missing declaration is caught even when a project's own source imports
#: them only lazily. Optional extras stay out until actually imported.
_KNOWN_RUNTIME_ROOTS = (
    "fasthtml",
    "fastapi",
    "uvicorn",
    "pywebview",
    "pydantic",
    "packaging",
)

#: Optional-extra roots. Imported by the framework lazily and therefore the
#: most common source of a frozen-app ModuleNotFoundError.
_OPTIONAL_EXTRA_ROOTS = (
    "fastmcp",
    "cryptography",
    "pynput",
    "pystray",
)

_SOURCE_SUFFIXES = (".py",)


def _module_root(node: ast.AST) -> Optional[str]:
    """The top-level import root of a module reference node."""
    if isinstance(node, ast.Name):
        return node.id.split(".")[0]
    if isinstance(node, ast.Attribute):
        current = node
        while isinstance(current, ast.Attribute):
            current = current.value  # type: ignore[assignment]
        return current.id.split(".")[0] if isinstance(current, ast.Name) else None
    return None


def _imports_in_file(path: Path) -> set[str]:
    """Static import roots of a Python file (empty if unreadable/unparsable)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError, ValueError):
        return set()
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(_root(node) for node in node.names)
        elif isinstance(node, ast.ImportFrom):
            # ``from a.b import c`` still pulls the module ``a.b``.
            if node.module and node.level == 0:
                roots.add(node.module.split(".")[0])
    return {root for root in roots if root}


def _root(alias: ast.alias) -> Optional[str]:
    return alias.name.split(".")[0]


def collect_hidden_imports(
    root: Path,
    settings: Any,
    extra_files: Optional[Iterable[Path]] = None,
) -> list[str]:
    """Return a deduplicated, sorted hidden-import list for *settings*.

    ``root`` is the project root that may contain an ``api/`` (or whatever
    ``settings.python.modules`` names); the business modules are validated as
    MODULE roots (their package part), because PyInstaller needs the root.
    ``extra_files`` are project files to scan in addition to the framework's
    own packaged tree (used by tests and by a future build-time warning).
    """
    del root  # the project tree under test is passed as extra_files
    modules = set(_KNOWN_RUNTIME_ROOTS)
    # Also include the declared business modules themselves (API modules are
    # written as ``api.api``, not ``api`` — PyInstaller needs that spelling).
    for module in getattr(settings.python, "modules", ()):
        if isinstance(module, str) and module.strip():
            modules.add(module.strip())

    for path in list(extra_files or []):
        modules.update(_imports_in_file(Path(path)))

    # The framework itself is packaged from this repo, not the user's project,
    # so scan it once when it is reachable.
    framework_root = Path(__file__).resolve().parents[2]
    if framework_root.is_dir():
        for source in framework_root.rglob("*.py"):
            modules.update(_imports_in_file(source))

    modules = {module for module in modules if module}
    return sorted(modules)


def format_hidden_imports(modules: Iterable[str]) -> str:
    """``hidden=[...]`` source fragment (used by specs and warnings)."""
    return "hidden=[" + ", ".join(repr(m) for m in sorted(set(modules))) + "]"


def summarize_missing_optional(modules: Iterable[str]) -> list[str]:
    """The optional-extra roots present in *modules* (a build-time warning)."""
    present = set(modules)
    return [root for root in _OPTIONAL_EXTRA_ROOTS if root in present]