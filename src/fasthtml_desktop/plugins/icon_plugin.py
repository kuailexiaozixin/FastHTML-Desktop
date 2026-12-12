"""Eighth official plugin: icon generation (``icon`` namespace).

Before 0.2.71 the icon generator (``commands/icon.py``) was reachable only from
the CLI (``forge icon``). An app that wants a "regenerate my icons" settings
page — build tools, asset pipelines, onboarding flows — had to shell out or
re-plumb a business method. This plugin exposes the same generator over the
bridge.

    icon.capability                 -> {"available", "backend"}
    icon.generate {source, output?} -> {"generated": [paths]}

Safety/diagnostics pinned by tests:

* **PIL is probed lazily** (the module imports it at top level, so the probe
  IS the import): a machine without Pillow reports ``available: False`` and
  ``generate`` refuses naming the install — never an import crash at startup;
* **output is confined to the project root** — the CLI writes to the assets
  dir, and the bridge surface must not become an arbitrary-write primitive:
  an explicit ``output`` outside the project (config dir) is refused BEFORE
  any file is touched;
* generator failures (missing source, non-square, <512, unreadable image)
  are ``INVALID_PARAMS`` carrying the generator's own message — the user is
  told exactly what is wrong with their image, not a generic bridge error;
* gating rides the SAME core_api mechanism (0.2.41/0.2.52).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin


class IconPlugin(Plugin):
    """Generate the three platform icons (png/ico/icns) from one source image."""

    name = "icon"

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        return {"capability": self._capability, "generate": self._generate}

    # --- plumbing ---------------------------------------------------------------------

    def _icon_module(self) -> Any:
        """The commands.icon module, probed lazily (it imports PIL at top level).

        Raises BridgeError naming the install when Pillow is absent — the
        capability probe and this loader share the decision (0.2.59's rule).
        """
        try:
            from ..commands import icon as icon_mod
        except ImportError as exc:
            raise BridgeError(
                "ICON_BACKEND_MISSING",
                f"图标生成需要 Pillow（pip install pillow）；当前不可用：{exc}",
            ) from exc
        return icon_mod

    def _available(self) -> bool:
        try:
            self._icon_module()
            return True
        except (BridgeError, ImportError):
            return False

    # --- commands ------------------------------------------------------------------------

    def _capability(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        available = self._available()
        return {"available": available, "backend": "pillow" if available else ""}

    def _generate(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        source_raw = kwargs.get("source", args[0] if args else None)
        output_raw = kwargs.get("output", args[1] if len(args) > 1 else None)
        if not isinstance(source_raw, str) or not source_raw.strip():
            raise BridgeError(
                "INVALID_PARAMS", f"source 必须是非空字符串（图片路径），得到 {source_raw!r}")
        if output_raw is not None and (not isinstance(output_raw, str) or not output_raw.strip()):
            raise BridgeError(
                "INVALID_PARAMS", f"output 必须是非空字符串或 null，得到 {output_raw!r}")

        settings = getattr(self._app, "settings", None)
        if settings is None:
            raise BridgeError("INTERNAL_ERROR", "icon 插件尚未 setup（未挂载到 Application）")

        project_root = Path(settings.config_path).resolve().parent
        source = Path(source_raw).expanduser()
        if output_raw is None:
            output = Path(settings.asset_dir).expanduser()
        else:
            output = Path(output_raw).expanduser()
            if not output.is_absolute():
                output = project_root / output
            output = output.resolve()
            if not output.is_relative_to(project_root):
                raise BridgeError(
                    "INVALID_PARAMS",
                    f"output 必须位于项目目录内：{output_raw!r}（解析为 {output}，项目根 {project_root}）",
                )

        icon_mod = self._icon_module()   # raises ICON_BACKEND_MISSING when absent
        try:
            generated = icon_mod.generate_icons(source, output)
        except icon_mod.IconError as exc:
            raise BridgeError("INVALID_PARAMS", str(exc)) from exc
        return {"generated": [str(p) for p in generated]}