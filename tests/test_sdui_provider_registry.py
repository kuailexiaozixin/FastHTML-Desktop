"""0.2.32 — register_sdui_provider must validate inputs and refuse duplicates.

Before 0.2.32, register_sdui_provider was a one-liner
(`_SDUI_PROVIDERS[name] = provider`), so:
  1. a non-string / empty name was accepted (get_sdui_provider(None) could "work"
     by accident; list_sdui_providers() could contain junk);
  2. a non-callable / non-async provider was accepted and only blew up at
     RENDER time, far from the registration site;
  3. registering the same name TWICE silently overwrote the first provider —
     a name collision lost a provider with no error.

Each test is a mutation check: revert the 0.2.32 fix in sdui.py and this file
goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import sdui


@pytest.fixture(autouse=True)
def clean_registry():
    """Snapshot/restore the module-global registry so tests stay isolated."""
    saved = dict(sdui._SDUI_PROVIDERS)
    sdui._SDUI_PROVIDERS.clear()
    yield
    sdui._SDUI_PROVIDERS.clear()
    sdui._SDUI_PROVIDERS.update(saved)


async def _good_provider():
    return ({"type": "column", "props": {}}, {})


def _good_provider_noop():
    pass


# --- 1. name validation -------------------------------------------------------

@pytest.mark.parametrize("bad", [None, "", "   ", 42, ("a",)])
def test_rejects_invalid_name(bad):
    with pytest.raises(ValueError, match="名称"):
        sdui.register_sdui_provider(bad, _good_provider)


def test_accepts_valid_name():
    sdui.register_sdui_provider("dashboard", _good_provider)
    assert sdui.get_sdui_provider("dashboard") is _good_provider
    assert "dashboard" in sdui.list_sdui_providers()


# --- 2. provider validation ---------------------------------------------------

@pytest.mark.parametrize("bad", [None, "not callable", 42, {"a": 1}])
def test_rejects_non_callable_provider(bad):
    with pytest.raises(ValueError, match="可调用"):
        sdui.register_sdui_provider("x", bad)


def test_rejects_sync_provider():
    """A sync function is not a valid SDUI provider (the contract says async)."""
    with pytest.raises(ValueError, match="async"):
        sdui.register_sdui_provider("x", _good_provider_noop)


def test_registration_does_not_execute_the_provider():
    """Validation must not CALL the provider (no side effect at registration)."""
    calls = {"n": 0}

    async def _counting():
        calls["n"] += 1
        return ({}, {})

    sdui.register_sdui_provider("x", _counting)
    assert calls["n"] == 0, "registration must not execute the provider body"


def test_accepts_async_callable_object():
    """A callable object with async __call__ is a valid provider."""
    class _Obj:
        async def __call__(self):
            return ({}, {})

    obj = _Obj()
    sdui.register_sdui_provider("x", obj)
    assert sdui.get_sdui_provider("x") is obj


# --- 3. duplicate registration ------------------------------------------------

def test_rejects_duplicate_name():
    sdui.register_sdui_provider("dash", _good_provider)

    async def _second():
        return ({"type": "text", "props": {}}, {})

    with pytest.raises(ValueError, match="已注册"):
        sdui.register_sdui_provider("dash", _second)
    # The FIRST provider must survive — no silent overwrite.
    assert sdui.get_sdui_provider("dash") is _good_provider


def test_get_unknown_returns_none():
    assert sdui.get_sdui_provider("nope") is None