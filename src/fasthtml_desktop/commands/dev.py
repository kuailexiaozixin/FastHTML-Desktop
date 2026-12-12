# Dev command: run the local ASGI server + native window via the runtime.
"""Dev command.

0.2.73: the startup orchestration is a dev-runner plugin
(``commands/dev_runner_plugin.py``); this command only resolves it
(``[packaging] devRunner`` > built-in ``default``) and calls it. An unknown
runner is a one-line ``[失败]`` + exit 1 (0.2.25 discipline), consistent with
0.2.72's build-backend handling. ``SettingsError`` /
``InstanceAlreadyRunning`` still propagate to ``cli.main``'s handler.
"""

from __future__ import annotations

from ..project import find_project_root, load_settings
from .dev_runner_plugin import find_dev_runner


def run(args: object) -> int:
    root = find_project_root()
    settings = load_settings(root)
    runner_name = str(getattr(getattr(settings, "packaging", None), "dev_runner", "") or "")
    try:
        runner = find_dev_runner(runner_name or None)
    except ValueError as exc:
        print(f"[失败] {exc}")
        return 1
    return runner.run(root, settings)
