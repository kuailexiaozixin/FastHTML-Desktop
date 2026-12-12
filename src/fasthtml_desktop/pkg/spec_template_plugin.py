"""PyInstaller spec templates as plugins (0.2.67 — "any functionality is plugin-ized").

Before 0.2.67 the ``.spec`` file was one hand-written f-string inside
``create_spec``. An app that needed a different spec (extra hooks, a one-dir
layout, a different exclude list) had to fork the framework.

This module turns spec generation into ordinary plugins:

* :class:`SpecTemplatePlugin` — ``render(ctx) -> str`` where ``ctx`` carries
  everything the template needs (settings, entry, datas, hidden modules,
  platform, icon, console flag);
* :class:`DefaultSpecTemplate` — the built-in template, reproducing the
  pre-0.2.67 f-string byte-for-byte;
* :func:`register_spec_template` — third-party templates, validated like every
  other registry here (0.2.32 discipline: non-empty name, callable render, no
  duplicates, and the built-in ``default`` cannot be squatted);
* :func:`find_spec_template` — resolution with an error that LISTS the
  available templates (a typo'd name in ``[packaging] specTemplate`` is a
  build-time failure the user must be able to diagnose).

``create_spec`` keeps its data-collection half (datas/hidden/icon checks)
and delegates the TEXT to the template — the split is between "what to
package" (framework) and "how to spell it in a .spec" (template plugin).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..plugin import Plugin


@dataclass
class SpecContext:
    """Everything a template needs to render a .spec file.

    Frozen: a template must not mutate the shared collection state (the datas
    list is shared with the caller's staging step).
    """
    settings: Any
    root: Path
    entry: Path
    datas: list[tuple[str, str]]
    hidden: list[str]
    system: str
    icon: Path
    console: bool = False


class SpecTemplatePlugin(Plugin):
    """A PyInstaller .spec template."""

    def render(self, ctx: SpecContext) -> str:
        """Return the complete .spec text for *ctx*."""
        raise NotImplementedError(
            f"{type(self).__name__} 必须实现 render(ctx) -> str"
        )


class DefaultSpecTemplate(SpecTemplatePlugin):
    """The built-in template — byte-identical to the pre-0.2.67 f-string."""

    name = "default"

    def render(self, ctx: SpecContext) -> str:
        settings = ctx.settings
        if ctx.system == "Linux":
            executable = f"""exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name={settings.project.name!r}, debug=False, console={ctx.console!r}, icon={str(ctx.icon)!r},
)
"""
            bundle = ""
        else:
            executable = f"""exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name={settings.project.name!r}, debug=False, console={ctx.console!r}, icon={str(ctx.icon)!r},
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name={settings.project.name!r})
"""
            bundle = ""
            if ctx.system == "Darwin":
                bundle = f"""app = BUNDLE(
    coll, name={str(settings.project.name + '.app')!r}, icon={str(ctx.icon)!r},
    bundle_identifier={settings.app_id!r}, version={settings.project.version!r},
)
"""
        return f"""# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
a = Analysis([{str(ctx.entry)!r}], pathex=[{str(ctx.root)!r}], binaries=[], datas={ctx.datas!r},
    hiddenimports={ctx.hidden!r} + collect_submodules('fasthtml'),
    hookspath=[], hooksconfig={{}}, runtime_hooks=[],
    excludes=['pygments.formatters.img'], noarchive=False)
pyz = PYZ(a.pure)
{executable}
{bundle}
"""


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_BUILTIN_SPEC_TEMPLATES: tuple[SpecTemplatePlugin, ...] = (DefaultSpecTemplate(),)
_SPEC_TEMPLATES: list[SpecTemplatePlugin] = []


def register_spec_template(plugin: Any) -> None:
    """Register a third-party spec template.

    Validated like every other registry in this framework (0.2.32 discipline):
    the plugin protocol is checked, ``render`` must be callable, and a name
    collision or a squat on the built-in ``default`` is refused outright.
    """
    from ..plugin import validate_plugin

    namespace = validate_plugin(plugin)
    if not callable(getattr(plugin, "render", None)):
        raise ValueError(f"spec 模板插件 {namespace!r} 必须提供 render(ctx)")
    if namespace == "default":
        raise ValueError(
            "spec 模板名 'default' 已被内建占用（蹲占内置模板，已拒绝）"
        )
    if any(p.name == namespace for p in iter_spec_templates()):
        raise ValueError(
            f"spec 模板已注册: {namespace}（重复注册会覆盖上一个，已拒绝）"
        )
    _SPEC_TEMPLATES.append(plugin)


def iter_spec_templates() -> list[SpecTemplatePlugin]:
    """Every spec template: builtins first, then registered third-party."""
    return list(_BUILTIN_SPEC_TEMPLATES) + list(_SPEC_TEMPLATES)


def find_spec_template(name: str | None = None) -> SpecTemplatePlugin:
    """Resolve a template by name (``None``/"" -> the default).

    An unknown name raises with the available list — a typo'd template name
    must be diagnosable, not silently fall back to the default (which would
    produce a spec the user did not ask for).
    """
    wanted = (name or "default").strip() or "default"
    for plugin in iter_spec_templates():
        if plugin.name == wanted:
            return plugin
    available = [p.name for p in iter_spec_templates()]
    raise ValueError(
        f"未知的 spec 模板: {wanted!r}；可用模板：{available}"
    )