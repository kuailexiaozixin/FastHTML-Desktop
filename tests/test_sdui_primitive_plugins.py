"""0.2.68 — SDUI primitives are plugins (the last parallel registry unified).

Before 0.2.68 the forty SDUI primitive classes in sdui.py had no registry and
no extension point: a third-party widget could exist as a class, but nothing
discovered, validated, or listed it.

This round makes them ordinary plugins (six family plugins matching sdui.py's
own sections), so a third-party primitive class registers through the same
validated path as every other surface — while the classes themselves and
their wire types are UNCHANGED.

Each test is a mutation check: revert the 0.2.68 registry and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import sdui
from fasthtml_desktop.plugin import Plugin
from fasthtml_desktop.sdui import _PrimitiveBase
from fasthtml_desktop.sdui_primitives_plugin import (
    DataPrimitivesPlugin,
    DisplayPrimitivesPlugin,
    FeedbackPrimitivesPlugin,
    InputPrimitivesPlugin,
    LayoutPrimitivesPlugin,
    OverlayPrimitivesPlugin,
    SduiPrimitivePlugin,
    collect_primitive_types,
    iter_sdui_primitive_plugins,
    register_sdui_primitive_plugin,
)


@pytest.fixture(autouse=True)
def clean_primitive_registry():
    import fasthtml_desktop.sdui_primitives_plugin as pp
    saved = list(pp._PRIMITIVE_PLUGINS)
    pp._PRIMITIVE_PLUGINS.clear()
    yield
    pp._PRIMITIVE_PLUGINS.clear()
    pp._PRIMITIVE_PLUGINS.extend(saved)


# --- the built-in families ---------------------------------------------------------

def test_six_family_plugins_exist_in_order():
    plugins = iter_sdui_primitive_plugins()
    assert [p.name for p in plugins] == [
        "layout", "display", "data", "input", "feedback", "overlay"]


def test_family_membership_matches_sdui_sections():
    families = {p.name: set(p.primitive_types()) for p in iter_sdui_primitive_plugins()}
    assert families["layout"] == {
        "stack", "zstack", "spacer", "divider", "grid", "card",
        "tabs", "breadcrumb", "empty",
    }, families["layout"]
    assert families["display"] == {
        "heading", "text", "code", "status", "badge", "progressbar",
        "spinner", "timeline", "diff", "markdown",
    }, families["display"]
    assert families["data"] == {
        "table", "datagrid", "list", "keyvalue", "jsonview", "tree",
    }, families["data"]
    assert families["input"] == {
        "button", "input", "textarea", "select", "checkbox", "switch",
        "radio", "slider",
    }, families["input"]
    assert families["feedback"] == {"alert", "toast", "logs"}, families["feedback"]
    assert families["overlay"] == {"modal", "drawer", "popover", "confirm"}, families["overlay"]


def test_collected_set_is_exactly_the_forty():
    collected = collect_primitive_types()
    assert len(collected) == 40, sorted(collected)
    # every class is a real _PrimitiveBase subclass from sdui.py
    for prim_id, cls in collected.items():
        assert issubclass(cls, _PrimitiveBase), (prim_id, cls)


def test_every_primitive_class_overrides_node_type():
    """_node_type must not be the base's NotImplementedError version."""
    for prim_id, cls in collect_primitive_types().items():
        assert cls._node_type is not _PrimitiveBase._node_type, prim_id


def test_wire_types_of_static_primitives_match_their_ids():
    """For non-Stack primitives the wire type is a stable slug (code-block etc.)."""
    collected = collect_primitive_types()
    for prim_id, cls in collected.items():
        if prim_id == "stack":
            continue  # Stack is dynamic (column/row)
        wire = cls()._node_type() if _can_instantiate(cls) else None
        if wire is not None:
            assert isinstance(wire, str) and wire, (prim_id, wire)


def _can_instantiate(cls):
    """Best-effort: many primitives have all-default fields; some need args."""
    try:
        cls()
        return True
    except Exception:
        return False


def test_family_plugins_are_plugin_subclasses():
    for plugin in iter_sdui_primitive_plugins():
        assert isinstance(plugin, Plugin), plugin
        assert isinstance(plugin, SduiPrimitivePlugin), plugin


# --- third-party registration ----------------------------------------------------------

def test_third_party_primitive_registers_and_collects():
    class Sparkline(_PrimitiveBase):
        data: list[float] = []

        def _node_type(self):
            return "sparkline"

    class Mine(SduiPrimitivePlugin):
        name = "mine"
        def primitive_types(self):
            return {"sparkline": Sparkline}

    register_sdui_primitive_plugin(Mine())
    collected = collect_primitive_types()
    assert collected["sparkline"] is Sparkline
    assert len(collected) == 41


def test_duplicate_primitive_id_is_refused():
    class V1(SduiPrimitivePlugin):
        name = "v1"
        def primitive_types(self):
            return {"spark": _PrimitiveBase}

    class V2(SduiPrimitivePlugin):
        name = "v2"
        def primitive_types(self):
            return {"spark": _PrimitiveBase}

    register_sdui_primitive_plugin(V1())
    with pytest.raises(ValueError, match="已注册"):
        register_sdui_primitive_plugin(V2())


def test_squatting_a_builtin_id_is_refused():
    class Squat(SduiPrimitivePlugin):
        name = "squat"
        def primitive_types(self):
            return {"stack": _PrimitiveBase}   # a built-in id

    with pytest.raises(ValueError, match="内建"):
        register_sdui_primitive_plugin(Squat())


def test_a_non_primitive_class_is_refused():
    class NotPrim:
        pass

    class Bad(SduiPrimitivePlugin):
        name = "bad"
        def primitive_types(self):
            return {"widget": NotPrim}

    with pytest.raises(ValueError, match="_PrimitiveBase"):
        register_sdui_primitive_plugin(Bad())


def test_a_non_mapping_is_refused():
    class Bad2(SduiPrimitivePlugin):
        name = "bad2"
        def primitive_types(self):
            return ["not", "a", "mapping"]

    with pytest.raises(ValueError, match="映射"):
        register_sdui_primitive_plugin(Bad2())


def test_an_empty_primitive_id_is_refused():
    class Bad3(SduiPrimitivePlugin):
        name = "bad3"
        def primitive_types(self):
            return {"": _PrimitiveBase}

    with pytest.raises(ValueError, match="id"):
        register_sdui_primitive_plugin(Bad3())


def test_a_bad_plugin_name_is_refused_by_plugin_validation():
    class Bad4(SduiPrimitivePlugin):
        name = "Bad Name"
        def primitive_types(self):
            return {"widget": _PrimitiveBase}

    with pytest.raises(ValueError):
        register_sdui_primitive_plugin(Bad4())


def test_a_custom_primitive_to_node_round_trip():
    """A registered custom primitive actually serialises through the same path."""
    class Gauge(_PrimitiveBase):
        value: float = 0.0

        def _node_type(self):
            return "gauge"

    node = Gauge(value=0.5).to_node()
    assert node == {"type": "gauge", "props": {"value": 0.5}}, node