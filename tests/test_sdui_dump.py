"""0.2.120 — headless SDUI tree dump (R3 first slice, rune-verification parity).

Rune's verification loop renders headlessly, dumps the element tree, and
drives it with scripted input. Our SDUI tree is already data, so the dump is
the whole surface: `dump_tree` canonicalizes any node value (primitive,
model, plain dict, list forest) into a JSON-serialisable dict tree that two
equivalent trees render EQUAL, and `dump_provider` renders a registered
provider headlessly. No pixels — pywebview exposes no screenshot surface.

Each test is a mutation check: revert the 0.2.120 dump and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop import dump_provider, dump_tree
from fasthtml_desktop.sdui import (
    SDUINode,
    Stack,
    dump_tree as sdui_dump_tree,
    node,
    register_sdui_provider,
)
from fasthtml_desktop.sdui import _SDUI_PROVIDERS


# --- single primitives ---------------------------------------------------------------------

def test_dump_a_single_primitive():
    out = dump_tree(Stack(direction="row", gap=8))
    assert out == {"type": "row", "props": {"gap": 8}, "children": []}, out


def test_dump_is_the_same_via_the_package_surface():
    """The lazy top-level export and the module function are one object."""
    assert dump_tree is sdui_dump_tree


# --- hand-built dict trees --------------------------------------------------------------------

def test_dump_a_nested_dict_tree():
    tree = node("column", [node("text", content="A"), node("text", content="B")], gap=16)
    out = dump_tree(tree)
    assert out["type"] == "column" and out["props"] == {"gap": 16}, out
    assert [c["props"]["content"] for c in out["children"]] == ["A", "B"], out
    assert all(set(c) == {"type", "props", "children"} for c in out["children"]), out


def test_dump_preserves_the_if_condition():
    tree = node("text", content="x")
    tree["if"] = "state.on"
    out = dump_tree(tree)
    assert out["if"] == "state.on", out


def test_dump_a_list_forest_gets_a_synthetic_root():
    out = dump_tree([node("text", content="a"), node("text", content="b")])
    assert out["type"] == "root" and out["props"] == {}, out
    assert [c["props"]["content"] for c in out["children"]] == ["a", "b"], out


def test_dump_nested_fragment_splices_into_the_parent():
    tree = {"type": "column", "props": {},
            "children": [[node("text", content="a")], node("text", content="b")]}
    out = dump_tree(tree)
    assert [c["props"]["content"] for c in out["children"]] == ["a", "b"], out


# --- models --------------------------------------------------------------------------------------

def test_dump_an_sdui_model_tree():
    model = SDUINode(type="column", props={"gap": 4},
                     children=[SDUINode(type="text", props={"content": "hi"})])
    out = dump_tree(model)
    assert out["type"] == "column" and out["props"] == {"gap": 4}, out
    assert out["children"] == [
        {"type": "text", "props": {"content": "hi"}, "children": []}], out


# --- canonicalisation ----------------------------------------------------------------------------

def test_equivalent_trees_dump_equal():
    """The property an agent diff relies on: same tree, equal dumps."""
    a = node("column", [node("text", content="x")], gap=8)
    b = node("column", [node("text", content="x")], gap=8)
    assert dump_tree(a) == dump_tree(b)
    assert dump_tree(a) == dump_tree(a)          # deterministic across calls


def test_non_json_props_are_coerced_deterministically():
    tree = node("text", content="x", path=Path("/tmp/a.png"), tags={"b", "a"})
    out = dump_tree(tree)
    assert out["props"]["path"] == str(Path("/tmp/a.png")), out
    assert out["props"]["tags"] == ["a", "b"], out     # sets sort deterministically


def test_unserialisable_prop_stringifies_instead_of_exploding():
    class _Widget:
        def __str__(self):
            return "<widget>"

    out = dump_tree(node("text", content=_Widget()))
    assert out["props"]["content"] == "<widget>", out


# --- guards ----------------------------------------------------------------------------------------

def test_depth_cap_raises_instead_of_truncating():
    deep = node("text", content="leaf")
    for _ in range(10):
        deep = node("column", [deep])
    with pytest.raises(ValueError, match="深度超过上限"):
        dump_tree(deep, max_depth=3)


def test_cycle_raises_clearly():
    cyclic: dict = {"type": "column", "props": {}, "children": []}
    cyclic["children"].append(cyclic)
    with pytest.raises(ValueError, match="循环"):
        dump_tree(cyclic)


def test_unknown_value_type_raises():
    with pytest.raises(ValueError, match="无法转储的类型"):
        dump_tree(42)


# --- providers, headless --------------------------------------------------------------------------------

@pytest.fixture
def _provider():
    name = "dump-test-provider"

    async def _provide():
        return (node("column", [node("text", content="from-provider")], gap=2),
                {"on": True})

    register_sdui_provider(name, _provide)
    try:
        yield name
    finally:
        _SDUI_PROVIDERS.pop(name, None)


def test_dump_provider_renders_and_dumps(_provider):
    import asyncio

    out = asyncio.run(dump_provider(_provider))
    assert out["type"] == "column" and out["props"] == {"gap": 2}, out
    assert out["children"][0]["props"] == {"content": "from-provider"}, out


def test_dump_unknown_provider_lists_what_is_registered(_provider):
    import asyncio

    with pytest.raises(ValueError, match="未注册"):
        asyncio.run(dump_provider("no-such-provider"))
    # (and the failure names the registered ones, never a silent fallback)
    try:
        asyncio.run(dump_provider("no-such-provider"))
    except ValueError as exc:
        assert _provider in str(exc), exc
