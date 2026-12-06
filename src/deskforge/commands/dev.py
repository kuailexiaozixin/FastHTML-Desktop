# Dev command: run the local ASGI server + native window via the runtime.
"""Dev command."""

from __future__ import annotations

from ..project import find_project_root, load_settings
from ..runtime import create_application


def run(args: object) -> int:
    root = find_project_root()
    settings = load_settings(root)
    create_application(settings).run(dev=True)
    return 0
