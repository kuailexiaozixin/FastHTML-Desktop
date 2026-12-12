"""0.2.121 — reactive SDUI binding: view(state) re-rendered by update (R2 first slice).

gpui's loop: mutate struct -> cx.notify() -> redraw. rune's loop: a
view(state) function re-executes on state. Ours: ``ReactiveProvider`` holds a
state dict; ``view(state)`` renders the tree; ``update(patch)`` merges and
returns the FRESH canonical tree (and fires on_change when a sink is wired).
The tree is always ``view(current_state)`` — state can never be hand-mutated
out of sync with its rendering.

Each test is a mutation check: revert the 0.2.121 binding and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import (
    ReactiveProvider,
    dump_provider,
    get_reactive_provider,
    list_reactive_providers,
    register_reactive_provider,
)
from fasthtml_desktop.sdui import _REACTIVE_PROVIDERS, _SDUI_PROVIDERS, node
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="RB"\nslug="rbt"\nversion="1.0.0"\n'
        'identifier="com.x.rbt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture(autouse=True)
def _clean_registries():
    yield
    for name in ("switch", "counter-x", "iso-view"):
        _REACTIVE_PROVIDERS.pop(name, None)
        _SDUI_PROVIDERS.pop(name, None)


def _switch_view(state):
    return node("column", [
        node("text", content="on" if state["on"] else "off"),
        node("badge", label=str(state["count"])),
    ], gap=8)


# --- the view(state) loop --------------------------------------------------------------------

def test_initial_tree_reflects_initial_state():
    provider = ReactiveProvider(_switch_view, {"on": False, "count": 0})
    tree = provider.tree()
    assert tree["type"] == "column" and tree["props"] == {"gap": 8}, tree
    contents = [c["props"].get("content", c["props"].get("label")) for c in tree["children"]]
    assert contents == ["off", "0"], tree


def test_update_merges_and_rerenders():
    provider = ReactiveProvider(_switch_view, {"on": False, "count": 0})
    tree = provider.update({"on": True, "count": 3})
    contents = [c["props"].get("content", c["props"].get("label")) for c in tree["children"]]
    assert contents == ["on", "3"], tree
    assert provider.state == {"on": True, "count": 3}


def test_tree_is_always_view_of_current_state():
    """The invariant: after any sequence of updates, tree() == view(state)."""
    provider = ReactiveProvider(_switch_view, {"on": False, "count": 0})
    provider.update({"count": 1})
    provider.update({"on": True})
    provider.update({"count": 2})
    assert provider.tree() == provider.update({})          # empty patch == re-render
    assert provider.dump() == provider.tree()


def test_on_change_fires_with_the_new_tree():
    seen = []
    provider = ReactiveProvider(_switch_view, {"on": False, "count": 0},
                                 on_change=seen.append)
    new_tree = provider.update({"on": True})
    assert len(seen) == 1 and seen[0] == new_tree, seen
    assert seen[0]["children"][0]["props"]["content"] == "on", seen


def test_empty_patch_does_not_notify():
    seen = []
    provider = ReactiveProvider(_switch_view, {"on": False, "count": 0},
                                 on_change=seen.append)
    provider.update({})
    assert seen == [], seen


def test_failing_on_change_sink_never_breaks_the_update():
    def _explode(_tree):
        raise RuntimeError("sink on fire")

    provider = ReactiveProvider(_switch_view, {"on": False, "count": 0},
                                 on_change=_explode)
    tree = provider.update({"on": True})       # must not raise
    assert tree["children"][0]["props"]["content"] == "on", tree


# --- state isolation -------------------------------------------------------------------------

def test_view_cannot_mutate_the_held_state():
    def _evil_view(state):
        state["on"] = "corrupted"
        state["injected"] = True
        return node("text", content="x")

    provider = ReactiveProvider(_evil_view, {"on": False})
    provider.tree()
    assert provider.state == {"on": False}, provider.state


def test_state_property_is_a_defensive_copy():
    provider = ReactiveProvider(_switch_view, {"on": False, "count": 0})
    snapshot = provider.state
    snapshot["on"] = True
    assert provider.state["on"] is False


def test_initial_state_is_copied_at_construction():
    initial = {"on": False, "count": 0}
    provider = ReactiveProvider(_switch_view, initial)
    initial["on"] = True
    assert provider.state["on"] is False


# --- validation --------------------------------------------------------------------------------

def test_non_callable_view_is_refused():
    with pytest.raises(ValueError, match="view"):
        ReactiveProvider("not-callable", {})


def test_non_mapping_initial_state_is_refused():
    with pytest.raises(ValueError, match="initial_state"):
        ReactiveProvider(_switch_view, ["not-a-dict"])


def test_non_mapping_patch_is_refused():
    provider = ReactiveProvider(_switch_view, {"on": False, "count": 0})
    with pytest.raises(ValueError, match="patch"):
        provider.update(["on"])


# --- registry ------------------------------------------------------------------------------------

def test_register_and_get_round_trip():
    provider = register_reactive_provider("switch", _switch_view,
                                          {"on": False, "count": 0})
    assert get_reactive_provider("switch") is provider
    assert "switch" in list_reactive_providers()
    provider.update({"on": True})
    assert get_reactive_provider("switch").state["on"] is True


def test_duplicate_registration_is_refused_by_name():
    register_reactive_provider("switch", _switch_view, {"on": False, "count": 0})
    with pytest.raises(ValueError, match="已注册"):
        register_reactive_provider("switch", _switch_view, {"on": True, "count": 1})


def test_bad_registration_names_are_refused():
    for bad in ("", "   ", None, 42):
        with pytest.raises(ValueError, match="名称"):
            register_reactive_provider(bad, _switch_view, {})


def test_unknown_reactive_provider_is_none():
    assert get_reactive_provider("never-registered") is None


# --- composition with the classic registry (0.2.120 dump_provider) -----------------------------

def test_reactive_provider_is_dumpable_via_dump_provider():
    import asyncio

    register_reactive_provider("switch", _switch_view, {"on": True, "count": 7})
    out = asyncio.run(dump_provider("switch"))
    contents = [c["props"].get("content", c["props"].get("label")) for c in out["children"]]
    assert contents == ["on", "7"], out


def test_reactive_update_is_visible_through_dump_provider():
    import asyncio

    provider = register_reactive_provider("counter-x", _switch_view,
                                          {"on": False, "count": 0})
    provider.update({"count": 41})
    out = asyncio.run(dump_provider("counter-x"))
    contents = [c["props"].get("content", c["props"].get("label")) for c in out["children"]]
    assert contents == ["off", "41"], out


def test_classic_registration_under_a_reactive_name_is_refused():
    """One name, one owner: the shared registry's duplicate rule covers both."""
    register_reactive_provider("switch", _switch_view, {"on": False, "count": 0})

    async def _other():
        return node("text", content="x"), {}

    with pytest.raises(ValueError, match="已注册"):
        from fasthtml_desktop import register_sdui_provider
        register_sdui_provider("switch", _other)


def test_view_errors_surface_at_render_not_registration():
    """A view is only run at tree() time; its failure is the caller's to see."""
    def _boom(_state):
        raise RuntimeError("view exploded")

    provider = ReactiveProvider(_boom, {})
    with pytest.raises(RuntimeError, match="view exploded"):
        provider.tree()


# --- Application binding (0.2.122): update() becomes a bridge event --------------------------

@pytest.fixture
def _app(settings):
    from fasthtml_desktop import Application
    return Application(settings)


def _record_emit(monkeypatch, app):
    events = []

    def _emit(event, data, window=None):
        events.append((event, data, window))

    monkeypatch.setattr(app.bridge, "emit", _emit)
    return events


@pytest.fixture(autouse=True)
def _clean_bindings():
    yield
    for name in ("bound-switch", "bound-counter"):
        _REACTIVE_PROVIDERS.pop(name, None)
        _SDUI_PROVIDERS.pop(name, None)


def test_bind_wires_updates_to_bridge_events(settings, monkeypatch, _app):
    provider = register_reactive_provider("bound-switch", _switch_view,
                                          {"on": False, "count": 0})
    events = _record_emit(monkeypatch, _app)
    returned = _app.bind_reactive_provider("bound-switch")
    assert returned is provider

    tree = provider.update({"on": True})
    assert events == [("sdui.bound-switch", tree, None)], events
    assert events[0][1]["children"][0]["props"]["content"] == "on", events


def test_bind_without_binding_emits_nothing(settings, monkeypatch, _app):
    """Unbound providers stay silent — binding is opt-in (no construction magic)."""
    provider = register_reactive_provider("bound-switch", _switch_view,
                                          {"on": False, "count": 0})
    events = _record_emit(monkeypatch, _app)
    provider.update({"on": True})
    assert events == [], events


def test_bind_routes_to_a_window_label(settings, monkeypatch, _app):
    provider = register_reactive_provider("bound-switch", _switch_view,
                                          {"on": False, "count": 0})
    events = _record_emit(monkeypatch, _app)
    _app.bind_reactive_provider("bound-switch", window="aux")
    provider.update({"count": 5})
    assert len(events) == 1 and events[0][0] == "sdui.bound-switch", events
    assert events[0][2] == "aux", events          # routed to the aux window


def test_bind_unknown_name_raises_listing_available(settings, _app):
    register_reactive_provider("bound-switch", _switch_view, {"on": False, "count": 0})
    with pytest.raises(ValueError, match="未注册"):
        _app.bind_reactive_provider("ghost")
    try:
        _app.bind_reactive_provider("ghost")
    except ValueError as exc:
        assert "bound-switch" in str(exc), exc    # the available list names it


def test_rebinding_replaces_the_previous_sink(settings, monkeypatch, _app):
    provider = register_reactive_provider("bound-counter", _switch_view,
                                          {"on": False, "count": 0})
    events = _record_emit(monkeypatch, _app)
    _app.bind_reactive_provider("bound-counter", window="main")
    _app.bind_reactive_provider("bound-counter", window="aux")
    provider.update({"count": 9})
    assert len(events) == 1 and events[0][2] == "aux", \
        f"only the latest binding may fire: {events}"


def test_set_on_change_validation(settings):
    provider = ReactiveProvider(_switch_view, {"on": False, "count": 0})
    with pytest.raises(ValueError, match="on_change"):
        provider.set_on_change("not-callable")  # type: ignore[arg-type]
    seen = []
    provider.set_on_change(seen.append)
    provider.update({"on": True})
    assert len(seen) == 1, seen
    provider.set_on_change(None)                # unwired: silent again
    provider.update({"on": False})
    assert len(seen) == 1, seen


def test_bound_empty_patch_emits_nothing(settings, monkeypatch, _app):
    provider = register_reactive_provider("bound-switch", _switch_view,
                                          {"on": False, "count": 0})
    events = _record_emit(monkeypatch, _app)
    _app.bind_reactive_provider("bound-switch")
    provider.update({})
    assert events == [], events


# --- reactive_tree: the initial-fetch face (0.2.123) ----------------------------------------

def test_reactive_tree_returns_the_current_render(settings, _app):
    provider = register_reactive_provider("bound-switch", _switch_view,
                                          {"on": True, "count": 4})
    tree = _app.reactive_tree("bound-switch")
    assert tree == provider.tree(), tree
    provider.update({"on": False})
    assert _app.reactive_tree("bound-switch") != tree   # tracks state, not a snapshot


def test_reactive_tree_unknown_name_lists_available(settings, _app):
    register_reactive_provider("bound-switch", _switch_view, {"on": False, "count": 0})
    with pytest.raises(ValueError, match="未注册"):
        _app.reactive_tree("ghost")
