# Scaffold a new FastHTML-Desktop app by copying the bundled template (no codegen).
"""New-project command."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

_TEMPLATE = Path(__file__).resolve().parents[3] / "templates" / "basic"


def run(name: str, directory: str | None = None) -> Path:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]*", name):
        raise ValueError("name must start with a letter")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    target = (Path(directory) if directory else Path.cwd()) / slug
    if target.exists():
        raise FileExistsError(str(target))
    if not _TEMPLATE.exists():
        raise FileNotFoundError(f"bundled template missing: {_TEMPLATE}")
    shutil.copytree(_TEMPLATE, target)
    repl = {"{{APP_NAME}}": name, "{{APP_SLUG}}": slug}
    for path in target.rglob("*"):
        if path.is_file():
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for old, new in repl.items():
                text = text.replace(old, new)
            path.write_text(text, encoding="utf-8")
    return target
