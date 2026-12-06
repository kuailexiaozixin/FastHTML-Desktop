"""SDUI primitives + provider registry contract — vendored from wesktop sdui.py (MIT).

40 Pydantic primitives serialise to the {type, props, children, if} node shape;
the provider registry maps names to async (ui_tree, state) callables. These are
pure data models, complementary to (not replacing) FastHTML SSR.
"""

import asyncio
import pytest

from fasthtml_desktop.sdui import (
    SDUINode, node, Stack, Heading, Button, DataGrid, Alert, Modal,
    register_sdui_provider, get_sdui_provider, list_sdui_providers,
)


def test_node_helper_shape():
    assert node("stack", [node("text", content="hi")], gap=8) == {
        "type": "stack", "props": {"gap": 8},
        "children": [{"type": "text", "props": {"content": "hi"}}],
    }


def test_stack_serialises_direction_into_type():
    s = Stack(direction="row", gap=16)
    assert s.to_node() == {"type": "row", "props": {"gap": 16}}


def test_heading_level_validated():
    with pytest.raises(Exception):
        Heading(content="x", level=9)


def test_if_condition_lifted_to_node_key():
    out = Button(label="go", if_condition="state.ready").to_node()
    assert out["if"] == "state.ready"
    assert "if_condition" not in out["props"]


def test_datagrid_props():
    out = DataGrid(data=[{"a": 1}], page_size=10).to_node()
    assert out["type"] == "data-grid"
    assert out["props"]["page_size"] == 10


def test_provider_registry_roundtrip():
    async def provider():
        return {"type": "stack"}, {"ready": True}

    register_sdui_provider("demo.view", provider)
    assert get_sdui_provider("demo.view") is provider
    assert "demo.view" in list_sdui_providers()
    ui, state = asyncio.run(get_sdui_provider("demo.view")())
    assert ui["type"] == "stack" and state["ready"] is True


def test_missing_provider_returns_none():
    assert get_sdui_provider("no.such.view") is None
