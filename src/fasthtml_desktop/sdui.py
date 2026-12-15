# [vendored from kuailexiaozixin/wesktop (MIT)] SDUI primitives + provider registry, verbatim.
# Source: https://github.com/kuailexiaozixin/wesktop

"""Pydantic schemas for all 40 SDUI (Server-Driven UI) primitives: layout containers, text, buttons, forms, tables, charts, and status indicators.

Each model validates and types the raw dict trees that apps build for
the dashboard's SDUIRenderer. Each model serialises to the exact dict
shape the renderer expects (``type``, ``props``, ``children``, optional
``if``).

Usage::

    from fasthtml_desktop.sdui import Stack, Button, Alert, node

    btn = Button(label="Deploy", variant="primary", command="deploy")
    print(btn.to_node())   # {"type": "button", "props": {"label": ...}}

    tree = node("stack", [node("heading", text="Hello", level=2)])

Grouping:
    Layout (9)   -- Stack, ZStack, Spacer, Divider, Grid, Card, Tabs, Breadcrumb, Empty
    Display (10) -- Heading, Text, Code, Status, Badge, ProgressBar, Spinner, Timeline, Diff, Markdown
    Data (6)     -- Table, DataGrid, List, KeyValue, JsonView, Tree
    Input (8)    -- Button, Input, TextArea, Select, Checkbox, Switch, Radio, Slider
    Feedback (3) -- Alert, Toast, Logs
    Overlay (4)  -- Modal, Drawer, Popover, Confirm
"""

from __future__ import annotations

import inspect
import threading
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Literal

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------


class SDUINode(BaseModel):
    """Base class for all SDUI nodes.

    Every node serialises to ``{"type": ..., "props": ..., "children": [...]}``
    with an optional ``"if"`` key for conditional rendering.
    """

    type: str
    children: list[SDUINode] = []
    props: dict[str, Any] = {}
    if_condition: str | None = Field(None, alias="if")

    model_config = {"populate_by_name": True, "serialize_by_alias": True}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def node(
    node_type: str,
    children: list[dict[str, Any]] | None = None,
    **props: Any,
) -> dict[str, Any]:
    """Build an SDUI node dict for use in providers.

    Quick, untyped helper -- no Pydantic validation, just dict construction
    matching the shape SDUIRenderer expects::

        node("heading", content="Hello", level=2)
        node("column", [node("text", content="A"), node("text", content="B")], gap=16)
    """
    result: dict[str, Any] = {"type": node_type, "props": props}
    if children:
        result["children"] = children
    return result


# ---------------------------------------------------------------------------
# Prop sub-models
# ---------------------------------------------------------------------------


class TabItem(BaseModel):
    """A single tab definition for Tabs."""

    label: str
    value: str


class BreadcrumbItem(BaseModel):
    """A single breadcrumb segment."""

    label: str
    href: str | None = None


class TimelineItem(BaseModel):
    """A single entry in a Timeline."""

    label: str
    time: str | None = None
    status: str | None = None
    detail: str | None = None


class ColumnDef(BaseModel):
    """A column definition for Table."""

    key: str
    label: str | None = None
    width: str | None = None


class KVEntry(BaseModel):
    """A key-value entry for KeyValue."""

    key: str | None = None
    label: str | None = None
    value: str | None = None


class OptionItem(BaseModel):
    """An option for Select, Radio, etc."""

    label: str
    value: str


class DataGridColumnDef(BaseModel):
    """A column definition for DataGrid."""

    key: str
    label: str
    sortable: bool = True
    filterable: bool = True
    width: int | None = None


# ---------------------------------------------------------------------------
# Internal base for primitives
# ---------------------------------------------------------------------------


class _PrimitiveBase(BaseModel):
    """Internal base for individual primitive props.

    Subclasses define typed props. ``to_node()`` serialises the primitive
    into the raw dict tree the renderer consumes. ``if_condition`` is
    lifted to the node-level ``"if"`` key.
    """

    if_condition: str | None = Field(None, exclude=True)

    # Field names (in addition to ``if_condition``) that subclasses want kept
    # out of the serialised ``props`` dict -- e.g. ``Stack`` excludes
    # ``direction`` because it is encoded into the node type instead.
    _excluded_fields: ClassVar[set[str]] = set()

    model_config = {"populate_by_name": True}

    def _node_type(self) -> str:
        raise NotImplementedError

    def to_node(self) -> dict[str, Any]:
        """Serialise to the dict shape SDUIRenderer expects."""
        props = self.model_dump(
            exclude={"if_condition", *self._excluded_fields},
            exclude_none=True,
            by_alias=True,
        )
        result: dict[str, Any] = {"type": self._node_type(), "props": props}
        if self.if_condition is not None:
            result["if"] = self.if_condition
        return result


# ---------------------------------------------------------------------------
# Layout (9)
# ---------------------------------------------------------------------------


class Stack(_PrimitiveBase):
    """Layout container -- renders as ``column`` or ``row`` depending on direction."""

    _excluded_fields = {"direction"}

    direction: Literal["column", "row"] = "column"
    gap: int | None = None
    align: str | None = None
    justify: str | None = None
    wrap: bool | None = None

    def _node_type(self) -> str:
        return self.direction


class ZStack(_PrimitiveBase):
    """Z-axis overlay container (position-absolute children)."""

    width: int | None = None
    height: int | None = None

    def _node_type(self) -> str:
        return "stack"


class Spacer(_PrimitiveBase):
    """Empty space with optional fixed height."""

    size: int | None = None

    def _node_type(self) -> str:
        return "spacer"


class Divider(_PrimitiveBase):
    """Horizontal line separator."""

    def _node_type(self) -> str:
        return "divider"


class Grid(_PrimitiveBase):
    """CSS-grid layout."""

    columns: int | str | None = None
    gap: int | None = None
    min_width: str | None = None

    def _node_type(self) -> str:
        return "grid"


class Card(_PrimitiveBase):
    """Elevated card container."""

    title: str | None = None
    subtitle: str | None = None
    padding: int | str | None = None
    elevated: bool | None = None

    def _node_type(self) -> str:
        return "card"


class Tabs(_PrimitiveBase):
    """Tab switcher."""

    items: list[TabItem] = []
    active: str | None = None

    def _node_type(self) -> str:
        return "tabs"


class Breadcrumb(_PrimitiveBase):
    """Navigation breadcrumb trail."""

    items: list[BreadcrumbItem] = []

    def _node_type(self) -> str:
        return "breadcrumb"


class Empty(_PrimitiveBase):
    """Empty-state placeholder."""

    message: str | None = None
    icon: str | None = None

    def _node_type(self) -> str:
        return "empty"


# ---------------------------------------------------------------------------
# Display (10)
# ---------------------------------------------------------------------------


class Heading(_PrimitiveBase):
    """Section heading (h1-h6)."""

    content: str = ""
    level: int = Field(default=2, ge=1, le=6)

    def _node_type(self) -> str:
        return "heading"


class Text(_PrimitiveBase):
    """Inline text span."""

    content: str = ""
    size: Literal["xs", "sm", "md", "lg", "xl"] | None = None
    weight: Literal["normal", "medium", "semibold", "bold"] | None = None
    color: str | None = None
    truncate: bool | None = None

    def _node_type(self) -> str:
        return "text"


class Code(_PrimitiveBase):
    """Syntax-highlighted code block."""

    content: str = ""
    language: str | None = None

    def _node_type(self) -> str:
        return "code-block"


class Status(_PrimitiveBase):
    """Status badge / indicator."""

    label: str = ""
    variant: Literal["success", "error", "warning", "info", "neutral"] = "neutral"

    def _node_type(self) -> str:
        return "status"


class Badge(_PrimitiveBase):
    """Small label / tag displayed as a rounded pill."""

    content: str = ""
    color: str | None = None

    def _node_type(self) -> str:
        return "badge"


class ProgressBar(_PrimitiveBase):
    """Horizontal progress bar."""

    value: float = Field(default=0, ge=0, le=100)
    color: str | None = None
    label: str | None = None

    def _node_type(self) -> str:
        return "progress-bar"


class Spinner(_PrimitiveBase):
    """Loading spinner."""

    size: Literal["sm", "md", "lg"] = "md"

    def _node_type(self) -> str:
        return "spinner"


class Timeline(_PrimitiveBase):
    """Vertical timeline of events."""

    items: list[TimelineItem] = []

    def _node_type(self) -> str:
        return "timeline"


class Diff(_PrimitiveBase):
    """Side-by-side or unified diff view."""

    old_text: str = ""
    new_text: str = ""
    language: str | None = None

    def _node_type(self) -> str:
        return "diff"


class Markdown(_PrimitiveBase):
    """Rendered Markdown content."""

    content: str = ""

    def _node_type(self) -> str:
        return "markdown"


# ---------------------------------------------------------------------------
# Data (6)
# ---------------------------------------------------------------------------


class Table(_PrimitiveBase):
    """Data table with typed columns."""

    columns: list[ColumnDef] = []
    rows_key: str | None = None

    def _node_type(self) -> str:
        return "table"


class DataGrid(_PrimitiveBase):
    """Interactive data grid with sorting, filtering, and pagination."""

    columns: list[DataGridColumnDef] = []
    data: list[dict[str, Any]] = []
    page_size: int = 25
    total_rows: int | None = None
    sortable: bool = True
    filterable: bool = True

    def _node_type(self) -> str:
        return "data-grid"


class List(_PrimitiveBase):
    """Iterable list whose children are stamped per item."""

    items_key: str | None = None

    def _node_type(self) -> str:
        return "list"


class KeyValue(_PrimitiveBase):
    """Key-value display (definition list)."""

    entries: list[KVEntry] = []

    def _node_type(self) -> str:
        return "key-value"


class JsonView(_PrimitiveBase):
    """Interactive JSON tree viewer."""

    data_key: str | None = None

    def _node_type(self) -> str:
        return "json-view"


class Tree(_PrimitiveBase):
    """Hierarchical tree view."""

    items_key: str | None = None
    label_key: str | None = None
    children_key: str | None = None

    def _node_type(self) -> str:
        return "tree"


# ---------------------------------------------------------------------------
# Input (8)
# ---------------------------------------------------------------------------


class Button(_PrimitiveBase):
    """Clickable button that dispatches a command."""

    label: str = ""
    variant: Literal["primary", "danger", "ghost", "outline"] = "primary"
    command: str | None = None
    confirm: str | None = None
    disabled: bool | str | None = None
    size: Literal["sm", "md"] | None = None

    def _node_type(self) -> str:
        return "button"


class Input(_PrimitiveBase):
    """Single-line text input."""

    name: str = ""
    label: str | None = None
    placeholder: str | None = None
    input_type: Literal["text", "number", "email", "password"] = Field(
        default="text", alias="type"
    )

    def _node_type(self) -> str:
        return "input"


class TextArea(_PrimitiveBase):
    """Multi-line text input."""

    name: str = ""
    label: str | None = None
    placeholder: str | None = None
    rows: int | None = None

    def _node_type(self) -> str:
        return "textarea"


class Select(_PrimitiveBase):
    """Dropdown select."""

    name: str = ""
    label: str | None = None
    options: list[OptionItem] = []
    placeholder: str | None = None

    def _node_type(self) -> str:
        return "select"


class Checkbox(_PrimitiveBase):
    """Boolean checkbox."""

    name: str = ""
    label: str | None = None
    checked: bool = False

    def _node_type(self) -> str:
        return "checkbox"


class Switch(_PrimitiveBase):
    """Toggle switch."""

    name: str = ""
    label: str | None = None
    checked: bool = False

    def _node_type(self) -> str:
        return "switch"


class Radio(_PrimitiveBase):
    """Radio button group."""

    name: str = ""
    label: str | None = None
    options: list[OptionItem] = []

    def _node_type(self) -> str:
        return "radio"


class Slider(_PrimitiveBase):
    """Numeric slider."""

    name: str = ""
    label: str | None = None
    min: float = 0
    max: float = 100
    step: float = 1
    value: float | None = None

    def _node_type(self) -> str:
        return "slider"


# ---------------------------------------------------------------------------
# Feedback (3)
# ---------------------------------------------------------------------------


class Alert(_PrimitiveBase):
    """Inline alert banner."""

    severity: Literal["info", "success", "warning", "error"] = "info"
    title: str | None = None
    message: str = ""

    def _node_type(self) -> str:
        return "alert"


class Toast(_PrimitiveBase):
    """Ephemeral toast notification."""

    message: str = ""
    variant: Literal["info", "success", "warning", "error"] = "info"
    duration_ms: int = 3000

    def _node_type(self) -> str:
        return "toast"


class Logs(_PrimitiveBase):
    """Streaming log viewer."""

    source_event: str | None = None
    max_lines: int = 200
    auto_scroll: bool = True

    def _node_type(self) -> str:
        return "logs"


# ---------------------------------------------------------------------------
# Overlay (4)
# ---------------------------------------------------------------------------


class Modal(_PrimitiveBase):
    """Overlay modal dialog."""

    title: str | None = None
    open_event: str | None = None
    close_event: str | None = None

    def _node_type(self) -> str:
        return "modal"


class Drawer(_PrimitiveBase):
    """Slide-in panel."""

    title: str | None = None
    position: Literal["left", "right"] = "right"
    width: str | None = None

    def _node_type(self) -> str:
        return "drawer"


class Popover(_PrimitiveBase):
    """Popover tooltip / flyout."""

    trigger: str | None = None
    placement: Literal["top", "bottom", "left", "right"] = "bottom"

    def _node_type(self) -> str:
        return "popover"


class Confirm(_PrimitiveBase):
    """Confirmation dialog before a destructive action."""

    title: str | None = None
    message: str = ""
    confirm_label: str = "Confirm"
    cancel_label: str = "Cancel"
    action: str | None = None

    def _node_type(self) -> str:
        return "confirm"


# Allow forward references in SDUINode.children to resolve.
SDUINode.model_rebuild()


# ---------------------------------------------------------------------------
# SDUI provider registry
# ---------------------------------------------------------------------------

_SDUI_PROVIDERS: dict[str, Callable[[], Awaitable[tuple[dict[str, Any], dict[str, Any]]]]] = {}


def register_sdui_provider(
    name: str,
    provider: Callable[[], Awaitable[tuple[dict[str, Any], dict[str, Any]]]] | object,
) -> None:
    """Register an SDUI provider by name.

    A provider is an async callable that returns ``(ui_tree, initial_state)``.

    0.2.32 hardens three gaps in the old one-liner (`_SDUI_PROVIDERS[name] = provider`):
      1. a non-string / empty ``name`` was accepted, so ``get_sdui_provider(None)``
         could "work" by accident and list_sdui_providers() could contain junk;
      2. a non-callable / non-async ``provider`` was accepted and only blew up
         later, at render time, far from the registration site;
      3. registering the SAME name twice silently overwrote the first provider —
         a name collision lost a provider with no error.

    0.2.64 accepts EITHER a bare async callable (the original contract,
    unchanged) OR a :class:`~fasthtml_desktop.plugin.SduiProviderPlugin`
    instance, whose ``provide`` method is registered. A plugin is validated by
    the plugin protocol (``validate_plugin``), and the given ``name`` must AGREE
    with the plugin's declared namespace — a plugin cannot silently register
    under a name it does not own.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError("SDUI provider 名称必须是非空字符串")
    name = name.strip()

    # 0.2.64: plugin instance path.
    from .plugin import Plugin, validate_plugin

    if isinstance(provider, Plugin):
        namespace = validate_plugin(provider)
        if namespace != name:
            raise ValueError(
                f"SDUI provider 名称 {name!r} 与插件自声明的命名空间 {namespace!r} 不一致（已拒绝）"
            )
        provide = getattr(provider, "provide", None)
        if not callable(provide):
            raise ValueError(f"SDUI provider 插件 {namespace!r} 必须提供 provide() 方法")
        # 0.2.64: an inherited-but-not-overridden provide() (the base raises
        # NotImplementedError at call time) is a registration-time bug, not a
        # render-time one — refuse it now so `get_sdui_provider(name)()` never
        # resolves to unimplemented code.
        from .plugin import SduiProviderPlugin
        if type(provider).provide is SduiProviderPlugin.provide:
            raise ValueError(
                f"SDUI provider 插件 {namespace!r} 没有重写 provide()"
                f"（{type(provider).__name__} 必须实现 provide()）"
            )
        provider = provide  # register the bound method

    if not callable(provider):
        raise ValueError(f"SDUI provider 必须是可调用对象（async 函数）: {name}")
    # 0.2.32: iscoroutinefunction 覆盖 async def 与 async __call__ 的可调用对象，
    # 且**不会调用 provider**——绝不能为了校验而执行一次业务代码。
    # 注意：对「带 async __call__ 的实例」要另查它的 __call__，单查实例本身
    # 在 CPython 里返回 False。
    is_async = inspect.iscoroutinefunction(provider) or inspect.iscoroutinefunction(
        getattr(provider, "__call__", None)
    )
    if not is_async:
        raise ValueError(
            f"SDUI provider 必须是 async 函数（返回 (ui_tree, initial_state)）: {name}"
        )
    if name in _SDUI_PROVIDERS:
        raise ValueError(f"SDUI provider 已注册: {name}（重复注册会覆盖上一个，已拒绝）")
    _SDUI_PROVIDERS[name] = provider


def get_sdui_provider(
    name: str,
) -> Callable[[], Awaitable[tuple[dict[str, Any], dict[str, Any]]]] | None:
    """Return the SDUI provider for *name*, or ``None`` if not registered."""
    return _SDUI_PROVIDERS.get(name)


def list_sdui_providers() -> list[str]:
    """Return a list of registered SDUI provider names."""
    return list(_SDUI_PROVIDERS.keys())


# ---------------------------------------------------------------------------
# Headless tree dump (0.2.120 — R3 first slice, rune headless-verification parity)
# ---------------------------------------------------------------------------
#
# Rune's verification loop is: render headlessly, dump the element tree,
# drive it with scripted input. Our SDUI tree is ALREADY data (dicts), so the
# dump is the whole surface: a canonical, JSON-serialisable rendering of any
# node value — primitives, models, plain dicts, or a provider's live tree —
# that an agent/test can diff without a window. No pixels (pywebview exposes
# no screenshot surface) — the tree is the inspection target.


def _dump_jsonable(value: Any) -> Any:
    """Coerce a prop value to plain JSON data (deterministic, lossy-by-rule).

    Falls back to ``str(value)`` for anything outside the JSON universe: a
    dump must never fail because a prop carried, say, a ``Path``.
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(k): _dump_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_dump_jsonable(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return [_dump_jsonable(v) for v in sorted(value, key=repr)]
    if isinstance(value, BaseModel):
        return _dump_jsonable(value.model_dump(by_alias=True, exclude_none=True))
    if isinstance(value, Path):
        return str(value)
    return str(value)


def _dump_dict_node(raw: Mapping[str, Any], depth: int, max_depth: int,
                    path_ids: set[int]) -> dict[str, Any]:
    children: list[dict[str, Any]] = []
    for child in raw.get("children") or []:
        if isinstance(child, (list, tuple)):
            # a nested fragment splices into the parent's child list
            children.extend(_dump_node(c, depth + 1, max_depth, path_ids)
                            for c in child)
        else:
            children.append(_dump_node(child, depth + 1, max_depth, path_ids))
    dumped: dict[str, Any] = {
        "type": str(raw.get("type", "node")),
        "props": _dump_jsonable(raw.get("props") or {}),
        "children": children,
    }
    if raw.get("if") is not None:
        dumped["if"] = _dump_jsonable(raw.get("if"))
    return dumped


def _dump_node(value: Any, depth: int, max_depth: int,
               path_ids: set[int]) -> dict[str, Any]:
    if depth > max_depth:
        raise ValueError(
            f"SDUI 树深度超过上限 {max_depth}（疑似循环引用或异常深的树）")
    marker = id(value)
    if marker in path_ids:
        raise ValueError("SDUI 树存在循环引用（同一对象出现在自己的子树中）")
    path_ids.add(marker)
    try:
        if isinstance(value, _PrimitiveBase):
            return _dump_dict_node(value.to_node(), depth, max_depth, path_ids)
        if isinstance(value, SDUINode):
            raw = value.model_dump(by_alias=True, exclude_none=True)
            return _dump_dict_node(raw, depth, max_depth, path_ids)
        if isinstance(value, Mapping):
            return _dump_dict_node(value, depth, max_depth, path_ids)
        if isinstance(value, BaseModel):
            raw = value.model_dump(by_alias=True, exclude_none=True)
            if isinstance(raw, Mapping):
                return _dump_dict_node(raw, depth, max_depth, path_ids)
            raise ValueError(
                f"无法转储的模型类型: {type(value).__name__}（期望 SDUINode/基础原语/dict）")
        raise ValueError(
            f"无法转储的类型: {type(value).__name__}"
            "（期望 SDUINode、_PrimitiveBase、dict 或 list）")
    finally:
        path_ids.discard(marker)


def dump_tree(value: Any, *, max_depth: int = 64) -> dict[str, Any]:
    """Canonical JSON-serialisable dump of an SDUI tree (0.2.120).

    Accepts a single node (primitive, ``SDUINode``, plain dict) or a
    list/tuple forest (wrapped in a synthetic ``root`` node). Every dumped
    node has exactly ``type`` / ``props`` / ``children`` (+ ``if`` when the
    source carried one), so two equivalent trees dump EQUAL — the property
    an agent-side diff relies on. Excessive depth or a reference cycle is a
    ``ValueError``, never a truncated silent lie.
    """
    if isinstance(value, (list, tuple)):
        return {
            "type": "root",
            "props": {},
            "children": [_dump_node(item, 1, max_depth, set()) for item in value],
        }
    return _dump_node(value, 0, max_depth, set())


async def dump_provider(name: str, *, max_depth: int = 64) -> dict[str, Any]:
    """Render provider *name* headlessly and dump its tree (0.2.120).

    Unknown names raise ``ValueError`` listing what IS registered — the same
    never-silent discipline as the registry itself.
    """
    provider = get_sdui_provider(name)
    if provider is None:
        raise ValueError(
            f"未注册的 SDUI provider: {name!r}（已注册：{list_sdui_providers()}）")
    tree, _initial_state = await provider()
    return dump_tree(tree, max_depth=max_depth)


# ---------------------------------------------------------------------------
# Tree queries (0.2.124 — R3 second slice: scripted location on dumped trees)
# ---------------------------------------------------------------------------
#
# Rune drives its apps by addressing elements in the dumped tree and
# injecting scripted input. The dumped tree is plain data here, so the input
# surface is addressing + the provider's action dispatch (above): find a
# node, read its state, dispatch the action a user gesture would cause.


def find_nodes(tree: Mapping[str, Any], *, type: str | None = None,
               where: Callable[[Mapping[str, Any]], bool] | None = None,
               ) -> list[dict[str, Any]]:
    """Every node in a dumped *tree* matching ``type`` and/or ``where`` (0.2.124).

    Depth-first pre-order (a parent precedes its children) — the order the
    renderer paints in, hence the order a script would walk. Both filters
    combine (AND); with neither, every node matches.
    """
    found: list[dict[str, Any]] = []

    def _walk(node: Mapping[str, Any]) -> None:
        if type is None or node.get("type") == type:
            if where is None or where(node):
                found.append(dict(node))
        for child in node.get("children") or []:
            if isinstance(child, Mapping):
                _walk(child)

    _walk(tree)
    return found


def node_at(tree: Mapping[str, Any], path: tuple[int, ...]) -> dict[str, Any]:
    """The node at child-index *path* in a dumped *tree* (0.2.124).

    ``path`` walks ``children`` by index from the root: ``()`` is the root,
    ``(2, 0)`` is the first child of the root's third child. A non-integer
    step or an out-of-range index is a ``ValueError`` naming the full path —
    a wrong address must fail loudly, never guess a neighbour.
    """
    current: Mapping[str, Any] = tree
    for depth, step in enumerate(path):
        if isinstance(step, bool) or not isinstance(step, int):
            raise ValueError(
                f"path[{depth}] 必须是整数子索引，得到 {step!r}（完整路径：{path!r}）")
        children = current.get("children") or []
        if not (0 <= step < len(children)):
            raise ValueError(
                f"path 越界：第 {depth} 层索引 {step} 不存在（共 {len(children)} 个子节点；"
                f"完整路径：{path!r}）")
        current = children[step]
    return dict(current)


# ---------------------------------------------------------------------------
# Reactive binding (0.2.121 — R2 first slice, gpui/rune parity on the model)
# ---------------------------------------------------------------------------
#
# gpui's loop: mutate a plain struct, call cx.notify(), the framework redraws.
# rune's loop: a view(state) function re-executes against current state.
# Ours (honestly, in webview terms): a ``view(state) -> tree`` pure function
# over a held state dict; ``update(patch)`` merges and re-renders, so the
# tree is ALWAYS ``view(current_state)`` — never a hand-mutated snapshot.
# Delivery stays app-owned (the framework has no render loop to owned):
# the app ships tree() however it ships trees today, typically by emitting
# the update() result through the bridge for the JS renderer to repaint.


class ReactiveProvider:
    """A state-bound SDUI provider: ``view(state)`` rendered on demand (0.2.121).

    ``update(patch)`` shallow-merges *patch* into the held state and returns
    the freshly rendered (canonical) tree; a non-empty patch also fires
    ``on_change(new_tree)`` when one was supplied — the app's cue to push the
    tree to the window. ``view`` receives a COPY of the state, so a view can
    never mutate the binding's source of truth.
    """

    def __init__(self, view: Callable[[dict[str, Any]], Any],
                 initial_state: Mapping[str, Any],
                 on_change: Callable[[dict[str, Any]], None] | None = None,
                 allowed_keys: set[str] | None = None) -> None:
        if not callable(view):
            raise ValueError(f"ReactiveProvider 的 view 必须是可调用对象: {view!r}")
        if not isinstance(initial_state, Mapping):
            raise ValueError(
                f"ReactiveProvider 的 initial_state 必须是 dict，得到 {initial_state!r}")
        # 0.2.152: an optional typed state schema. When declared, the initial
        # state AND every later patch must stay inside the declared key set —
        # a typo'd key is refused BY NAME (Native SDK's typed-message parity).
        self._allowed_keys: set[str] | None = set(allowed_keys) if allowed_keys is not None else None
        if self._allowed_keys is not None:
            unknown = sorted(set(initial_state) - self._allowed_keys)
            if unknown:
                raise ValueError(
                    f"initial_state 含未声明的状态键: {unknown}"
                    f"（声明的键集：{sorted(self._allowed_keys)}）")
        self._view = view
        self._state: dict[str, Any] = dict(initial_state)
        self._on_change = on_change
        self._lock = threading.Lock()
        # 0.2.124: named actions — the scripted-input surface (see dispatch()).
        self._actions: dict[str, Callable[..., Any]] = {}

    @property
    def state(self) -> dict[str, Any]:
        """A defensive copy of the current state."""
        with self._lock:
            return dict(self._state)

    def set_on_change(self, fn: Callable[[dict[str, Any]], None] | None) -> None:
        """(Re)bind the change sink (0.2.122) — ``None`` unwires it.

        This is the wiring seam ``Application.bind_reactive_provider`` uses;
        a non-callable non-None value is refused (``ValueError``) so wiring
        mistakes fail at bind time, not mid-update.
        """
        if fn is not None and not callable(fn):
            raise ValueError(f"on_change 必须是可调用对象或 None，得到 {fn!r}")
        with self._lock:
            self._on_change = fn

    # --- scripted actions (0.2.124): the headless drive surface ---------------------------

    @property
    def actions(self) -> list[str]:
        """Registered action names, sorted (discovery without dispatching)."""
        with self._lock:
            return sorted(self._actions)

    def add_action(self, name: str,
                   fn: Callable[..., Mapping[str, Any] | None]) -> None:
        """Register a named state transition (0.2.124).

        ``fn(state_copy, **kwargs)`` returns a patch Mapping (merged exactly
        like :meth:`update`) or ``None`` for "no state change". Duplicate
        names and non-callables are refused by name, at registration time —
        the same never-silent discipline as every registry in this module.
        """
        if not isinstance(name, str) or not name.strip():
            raise ValueError("action 名称必须是非空字符串")
        if not callable(fn):
            raise ValueError(f"action {name!r} 必须是可调用对象，得到 {fn!r}")
        with self._lock:
            if name in self._actions:
                raise ValueError(
                    f"action 已注册: {name!r}（已有：{sorted(self._actions)}）")
            self._actions[name] = fn

    def dispatch(self, name: str, **kwargs: Any) -> dict[str, Any]:
        """Apply action *name* and return the fresh tree (0.2.124).

        Unknown actions raise ``ValueError`` listing what IS registered. A
        ``None`` patch means "no state change": the tree is re-rendered and
        returned, but no change event fires (same rule as an empty update).
        """
        with self._lock:
            fn = self._actions.get(name)
            if fn is None:
                raise ValueError(
                    f"未注册的 action: {name!r}（已注册：{sorted(self._actions)}）")
            patch = fn(dict(self._state), **kwargs)
        if patch is None:
            return self.tree()
        return self.update(patch)

    def tree(self) -> dict[str, Any]:
        """Render ``view(state)`` now, canonicalised via :func:`dump_tree`."""
        with self._lock:
            rendered = self._view(dict(self._state))
            return dump_tree(rendered)

    def update(self, patch: Mapping[str, Any]) -> dict[str, Any]:
        """Merge *patch* into the state and return the fresh tree.

        An empty patch is a no-op render (no ``on_change``); a real change
        notifies the sink with the new tree, under the lock, so concurrent
        updaters never observe interleaved state.
        """
        if not isinstance(patch, Mapping):
            raise ValueError(f"update 的 patch 必须是 dict，得到 {patch!r}")
        if self._allowed_keys is not None:
            unknown = sorted(set(patch) - self._allowed_keys)
            if unknown:
                raise ValueError(
                    f"update 含未声明的状态键: {unknown}"
                    f"（声明的键集：{sorted(self._allowed_keys)}）")
        with self._lock:
            if patch:
                self._state.update(patch)
            rendered = dump_tree(self._view(dict(self._state)))
            notify = self._on_change if patch else None
        if notify is not None:
            try:
                notify(rendered)
            except Exception:
                pass     # a failing sink must never break the binding (emit discipline)
        return rendered

    def dump(self) -> dict[str, Any]:
        """``dump_tree`` of the current render — == ``tree()`` today (0.2.121)."""
        return self.tree()

    async def _as_provider(self) -> tuple[dict[str, Any], dict[str, Any]]:
        """The legacy provider contract: ``(current_tree, current_state)``."""
        return self.tree(), self.state


_REACTIVE_PROVIDERS: dict[str, ReactiveProvider] = {}


def register_reactive_provider(
    name: str,
    view: Callable[[dict[str, Any]], Any],
    initial_state: Mapping[str, Any],
    on_change: Callable[[dict[str, Any]], None] | None = None,
) -> ReactiveProvider:
    """Register a reactive binding under *name* and return the live provider.

    Same registry discipline as :func:`register_sdui_provider` (non-empty
    name, duplicates refused by name). The binding is ALSO registered in the
    classic provider registry via an async adapter, so existing consumers
    (``await get_sdui_provider(name)()``, now including :func:`dump_provider`)
    see the CURRENT tree — registering a classic provider under the same name
    afterwards is refused as a duplicate, by the shared registry's own rule.
    """
    if not isinstance(name, str) or not name.strip():
        raise ValueError("reactive provider 名称必须是非空字符串")
    name = name.strip()
    if name in _REACTIVE_PROVIDERS:
        raise ValueError(f"reactive provider 已注册: {name}（重复注册已拒绝）")
    provider = ReactiveProvider(view, initial_state, on_change=on_change)
    register_sdui_provider(name, provider._as_provider)
    _REACTIVE_PROVIDERS[name] = provider
    return provider


def get_reactive_provider(name: str) -> ReactiveProvider | None:
    """Return the reactive binding for *name*, or ``None`` if not registered."""
    return _REACTIVE_PROVIDERS.get(name)


def list_reactive_providers() -> list[str]:
    """Return the registered reactive provider names."""
    return list(_REACTIVE_PROVIDERS.keys())
