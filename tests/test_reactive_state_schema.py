"""0.2.152 — reactive bindings accept a typed state schema (Native SDK parity).

Native SDK dispatches TYPED messages to update; a wrong message name fails at
registration, not silently. Our ReactiveProvider's update(patch) merged any
dict, so a typo'd state key silently became a new key and the view kept
rendering with a corrupted model. With a declared key set the binding now
refuses unknown keys BY NAME, listing the valid ones — the same registry
discipline every other surface in this framework already applies.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.sdui import ReactiveProvider


def _view(state):
    return {"type": "text", "props": {"content": state.get("name", "")}}


def test_declared_keys_accept_valid_patch():
    p = ReactiveProvider(_view, {"name": "Ada"}, allowed_keys={"name"})
    p.update({"name": "Grace"})
    assert p.state["name"] == "Grace"


def test_unknown_key_is_refused_by_name():
    p = ReactiveProvider(_view, {"name": "Ada"}, allowed_keys={"name"})
    with pytest.raises(ValueError) as exc:
        p.update({"naem": "typo"})
    msg = str(exc.value)
    assert "naem" in msg, msg
    assert "name" in msg, msg          # the valid key is listed too


def test_no_declared_keys_keeps_the_old_permissive_behaviour():
    p = ReactiveProvider(_view, {"name": "Ada"})
    p.update({"other": 1})
    assert p.state["other"] == 1


def test_action_patch_is_validated_too():
    p = ReactiveProvider(_view, {"name": "Ada"}, allowed_keys={"name"})
    p.add_action("typo", lambda state: {"naem": state["name"]})
    with pytest.raises(ValueError):
        p.dispatch("typo")


def test_initial_state_must_satisfy_the_schema():
    with pytest.raises(ValueError) as exc:
        ReactiveProvider(_view, {"naem": "Ada"}, allowed_keys={"name"})
    assert "naem" in str(exc.value)
