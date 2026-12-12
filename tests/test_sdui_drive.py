"""0.2.124 — scripted input on dumped trees: find + dispatch (R3 second slice).

Rune's headless loop is: dump the element tree, address an element, drive it
with scripted input, re-dump and assert. The dumped tree is plain data, so
the input surface here is addressing (``find_nodes``/``node_at``) plus state
actions (``ReactiveProvider.add_action`` / ``dispatch``) — the same loop at
the layer this architecture actually has. No pixel surface is claimed
(pywebview exposes no screenshot API; see BENCHMARK §0 R3).

Each test is a mutation check: revert the 0.2.124 drive surface and this file
goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import ReactiveProvider, dump_tree, find_nodes, node_at
from fasthtml_desktop.sdui import node


def _counter_view(state):
    return node("column", [
        node("text", content=str(state["count"]), id="count-label"),
        node("badge", label="on" if state["on"] else "off"),
    ])


@pytest.fixture
def provider():
    p = ReactiveProvider(_counter_view, {"count": 0, "on": False})
    p.add_action("increment", lambda s: {"count": s["count"] + 1})
    p.add_action("toggle", lambda s: {"on": not s["on"]})
    p.add_action("noop", lambda s: None)
    return p


# --- tree queries --------------------------------------------------------------------------------------

def test_find_by_type_in_preorder(provider):
    provider.dispatch("increment")
    tree = provider.tree()
    texts = find_nodes(tree, type="text")
    assert [t["props"]["content"] for t in texts] == ["1"], texts
    badges = find_nodes(tree, type="badge")
    assert [b["props"]["label"] for b in badges] == ["off"], badges
    everything = find_nodes(tree)
    assert [n["type"] for n in everything] == ["column", "text", "badge"], everything


def test_find_by_predicate_and_combined_filters(provider):
    tree = provider.tree()
    labelled = find_nodes(tree, where=lambda n: n["props"].get("id") == "count-label")
    assert len(labelled) == 1 and labelled[0]["type"] == "text", labelled
    both = find_nodes(tree, type="text",
                      where=lambda n: n["props"].get("id") == "count-label")
    assert len(both) == 1, both
    none = find_nodes(tree, type="text",
                      where=lambda n: n["props"].get("id") == "missing")
    assert none == [], none


def test_node_at_walks_child_indices(provider):
    tree = provider.tree()
    assert node_at(tree, ())["type"] == "column"
    assert node_at(tree, (0,))["props"]["content"] == "0"
    assert node_at(tree, (1,))["type"] == "badge"


def test_node_at_failures_name_the_path(provider):
    tree = provider.tree()
    with pytest.raises(ValueError, match="越界"):
        node_at(tree, (5,))
    with pytest.raises(ValueError, match="完整路径"):
        node_at(tree, (0, 3))
    with pytest.raises(ValueError, match="整数子索引"):
        node_at(tree, ("0",))          # type: ignore[arg-type]
    with pytest.raises(ValueError, match="整数子索引"):
        node_at(tree, (True,))         # type: ignore[arg-type]  (bool is not an index)


# --- action dispatch -----------------------------------------------------------------------------------

def test_dispatch_applies_the_action_and_rerenders(provider):
    tree = provider.dispatch("increment")
    assert tree["children"][0]["props"]["content"] == "1", tree
    assert provider.state["count"] == 1
    tree2 = provider.dispatch("toggle")
    assert tree2["children"][1]["props"]["label"] == "on", tree2


def test_dispatch_unknown_action_lists_the_registered_ones(provider):
    with pytest.raises(ValueError, match="未注册的 action"):
        provider.dispatch("explode")
    try:
        provider.dispatch("explode")
    except ValueError as exc:
        assert "increment" in str(exc) and "toggle" in str(exc), exc


def test_dispatch_none_patch_rerenders_without_notifying():
    seen = []
    provider = ReactiveProvider(_counter_view, {"count": 0, "on": False},
                                on_change=seen.append)
    provider.add_action("noop", lambda s: None)
    tree = provider.dispatch("noop")
    assert tree["children"][0]["props"]["content"] == "0", tree
    assert seen == [], seen                       # no state change -> no event


def test_dispatch_real_patch_notifies_like_update():
    seen = []
    provider = ReactiveProvider(_counter_view, {"count": 0, "on": False},
                                on_change=seen.append)
    provider.add_action("increment", lambda s: {"count": s["count"] + 1})
    tree = provider.dispatch("increment")
    assert len(seen) == 1 and seen[0] == tree, seen


def test_action_cannot_corrupt_state_by_mutating_its_argument(provider):
    def _evil(state):
        state["count"] = 999
        return None                     # no patch: the mutation must not persist

    provider.add_action("evil", _evil)
    provider.dispatch("evil")
    assert provider.state["count"] == 0, provider.state


def test_action_kwargs_reach_the_handler(provider):
    provider.add_action("add", lambda s, by=1: {"count": s["count"] + by})
    provider.dispatch("add", by=5)
    assert provider.state["count"] == 5


def test_actions_listing_is_sorted(provider):
    assert provider.actions == ["increment", "noop", "toggle"]


def test_duplicate_action_registration_is_refused(provider):
    with pytest.raises(ValueError, match="已注册"):
        provider.add_action("increment", lambda s: {})


@pytest.mark.parametrize("bad_name", ["", "   ", None, 42])
def test_bad_action_names_are_refused(provider, bad_name):
    with pytest.raises(ValueError, match="名称"):
        provider.add_action(bad_name, lambda s: {})   # type: ignore[arg-type]


def test_non_callable_action_is_refused(provider):
    with pytest.raises(ValueError, match="可调用"):
        provider.add_action("x", "not-callable")     # type: ignore[arg-type]


def test_action_returning_a_non_mapping_patch_is_refused(provider):
    provider.add_action("bad", lambda s: ["not-a-dict"])   # type: ignore[return-value]
    with pytest.raises(ValueError, match="patch"):
        provider.dispatch("bad")


# --- the headless loop, end to end ---------------------------------------------------------------------

def test_the_headless_drive_loop(provider):
    """dump -> find -> dispatch -> re-dump -> assert: rune's loop, our layers."""
    before = provider.dump()
    label = find_nodes(before, where=lambda n: n["props"].get("id") == "count-label")
    assert len(label) == 1 and label[0]["props"]["content"] == "0", label

    provider.dispatch("increment")
    provider.dispatch("increment")
    provider.dispatch("toggle")

    after = provider.dump()
    assert node_at(after, (0,))["props"]["content"] == "2", after
    assert node_at(after, (1,))["props"]["label"] == "on", after
    assert after != before
