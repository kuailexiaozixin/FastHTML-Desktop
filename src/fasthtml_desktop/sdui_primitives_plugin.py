"""SDUI primitive plugins (0.2.68 — "any functionality is plugin-ized").

Before 0.2.68 the SDUI primitive set was forty Pydantic classes inside
``sdui.py`` with no registry and no extension point: a third-party widget
could exist as a class, but nothing discovered, validated, or listed it —
and providers had no way to know what primitives were available beyond
importing the module and reading source.

This module turns the primitive set into ordinary plugins, mirroring the
other stations (0.2.61–0.2.67):

* :class:`SduiPrimitivePlugin` — a ``Plugin`` whose ``primitive_types()``
  returns ``{primitive_id: class}`` (ids are the class-name slugs: ``stack``,
  ``datagrid``, ``jsonview`` …; the WIRE type still comes from each class's
  ``_node_type()``, so ``Stack``'s dynamic column/row is untouched);
* six first-party family plugins matching sdui.py's own section structure
  (Layout 9 / Display 10 / Data 6 / Input 8 / Feedback 3 / Overlay 4 = 40);
* :func:`register_sdui_primitive_plugin` — validated like every other
  registry here (plugin protocol, mapping of ``_PrimitiveBase`` subclasses,
  no duplicate ids, no squatting a built-in id);
* :func:`collect_primitive_types` — the single flat map (built-ins +
  registered), the same collection point pattern as 0.2.65's MCP tools.

The primitive CLASSES themselves are unchanged — sdui.py keeps defining them;
this module only organises their registration.
"""
from __future__ import annotations

from typing import Any, Mapping

from .plugin import Plugin, validate_plugin


class SduiPrimitivePlugin(Plugin):
    """A plugin contributing SDUI primitive classes."""

    def primitive_types(self) -> Mapping[str, type]:
        """Return ``{primitive_id: _PrimitiveBase subclass}``."""
        return {}


def _slug(class_name: str) -> str:
    """The canonical primitive id for a class name (``DataGrid`` -> ``datagrid``)."""
    return class_name.lower()


# ---------------------------------------------------------------------------
# The six first-party family plugins (sdui.py's own sections, verbatim classes)
# ---------------------------------------------------------------------------

def _family(plugin_name: str, class_names: tuple[str, ...]) -> type[SduiPrimitivePlugin]:
    """Build one family plugin class over the named sdui classes.

    The classes are imported lazily inside ``primitive_types()`` so this
    module never cycles with ``sdui.py`` at import time.
    """

    def _primitive_types(self) -> Mapping[str, type]:
        import fasthtml_desktop.sdui as sdui_mod

        result: dict[str, type] = {}
        for class_name in class_names:
            cls = getattr(sdui_mod, class_name)
            result[_slug(class_name)] = cls
        return result

    return type(
        _family.__name__ + "_" + plugin_name,
        (SduiPrimitivePlugin,),
        {"name": plugin_name, "primitive_types": _primitive_types},
    )


LayoutPrimitivesPlugin = _family("layout", (
    "Stack", "ZStack", "Spacer", "Divider", "Grid", "Card",
    "Tabs", "Breadcrumb", "Empty",
))
DisplayPrimitivesPlugin = _family("display", (
    "Heading", "Text", "Code", "Status", "Badge", "ProgressBar",
    "Spinner", "Timeline", "Diff", "Markdown",
))
DataPrimitivesPlugin = _family("data", (
    "Table", "DataGrid", "List", "KeyValue", "JsonView", "Tree",
))
InputPrimitivesPlugin = _family("input", (
    "Button", "Input", "TextArea", "Select", "Checkbox", "Switch",
    "Radio", "Slider",
))
FeedbackPrimitivesPlugin = _family("feedback", (
    "Alert", "Toast", "Logs",
))
OverlayPrimitivesPlugin = _family("overlay", (
    "Modal", "Drawer", "Popover", "Confirm",
))


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_BUILTIN_PRIMITIVE_PLUGINS: tuple[SduiPrimitivePlugin, ...] = (
    LayoutPrimitivesPlugin(), DisplayPrimitivesPlugin(), DataPrimitivesPlugin(),
    InputPrimitivesPlugin(), FeedbackPrimitivesPlugin(), OverlayPrimitivesPlugin(),
)
_PRIMITIVE_PLUGINS: list[SduiPrimitivePlugin] = []


def _builtin_primitive_ids() -> frozenset[str]:
    collected: set[str] = set()
    for plugin in _BUILTIN_PRIMITIVE_PLUGINS:
        collected.update(plugin.primitive_types())
    return frozenset(collected)


def register_sdui_primitive_plugin(plugin: Any) -> None:
    """Register a third-party SDUI primitive plugin (0.2.32 discipline).

    The plugin is validated by the plugin protocol plus its own surface:
    ``primitive_types()`` must return a mapping of ids to ``_PrimitiveBase``
    subclasses, every id must be a non-empty slug, no id may duplicate an
    existing one, and no id may SQUAT a built-in primitive id.
    """
    namespace = validate_plugin(plugin)
    types_map = plugin.primitive_types()
    if not isinstance(types_map, Mapping):
        raise ValueError(
            f"SDUI 原语插件 {namespace!r} 的 primitive_types() 必须返回 {{id: 类}} 映射"
        )
    from .sdui import _PrimitiveBase

    for prim_id, cls in types_map.items():
        if not isinstance(prim_id, str) or not prim_id.strip():
            raise ValueError(f"SDUI 原语插件 {namespace!r} 含空原语 id: {prim_id!r}")
        if not (isinstance(cls, type) and issubclass(cls, _PrimitiveBase)):
            raise ValueError(
                f"SDUI 原语插件 {namespace!r} 的 {prim_id!r} 不是 _PrimitiveBase 子类"
            )
    builtin_ids = _builtin_primitive_ids()
    for prim_id in types_map:
        if prim_id in builtin_ids:
            raise ValueError(
                f"SDUI 原语 id {prim_id!r} 已被内建原语占用（蹲占内建原语 id，已拒绝）"
            )
    existing = collect_primitive_types()
    for prim_id in types_map:
        if prim_id in existing:
            raise ValueError(
                f"SDUI 原语已注册: {prim_id}（重复注册会覆盖上一个，已拒绝）"
            )
    _PRIMITIVE_PLUGINS.append(plugin)


def iter_sdui_primitive_plugins() -> list[SduiPrimitivePlugin]:
    """Every primitive plugin: builtins first, then registered third-party."""
    return list(_BUILTIN_PRIMITIVE_PLUGINS) + list(_PRIMITIVE_PLUGINS)


def collect_primitive_types() -> dict[str, type]:
    """The flat ``{primitive_id: class}`` map (40 built-ins + registered)."""
    collected: dict[str, type] = {}
    for plugin in iter_sdui_primitive_plugins():
        collected.update(plugin.primitive_types())
    return collected