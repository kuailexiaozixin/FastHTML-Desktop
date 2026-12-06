"""API hardening (RED first) — pitfalls found during API testing.

1. register_api(ClassObject) silently registered unbound functions that always
   fail at call time with INVALID_PARAMS (missing self). Should auto-instantiate
   or reject clearly.
2. register_api(module) with class-wrapped @api_method gave an unhelpful error;
   it should tell the developer how to fix it (module-level functions).
3. build_mcp_server type hint says dict but receives a read-only Mapping.
"""
from __future__ import annotations

import types

import pytest

from fasthtml_desktop.bridge import Bridge, api_method


class _Api:
    @api_method("api.greet")
    def greet(self):
        return "hi"


def test_register_class_object_is_callable_or_rejected():
    """Passing a class (not instance) must not leave an un-callable RPC."""
    b = Bridge()
    b.register_api(_Api)  # class object
    name = "api.greet"
    assert name in b.methods
    result = b.call(name)
    assert result["ok"] is True, f"registered class API must be callable, got {result}"


def test_register_module_with_only_class_has_actionable_error():
    """A module whose @api_method lives in a class must guide the developer."""
    module = types.ModuleType("bad_api")
    module.Api = _Api
    b = Bridge()
    with pytest.raises(ValueError) as exc:
        b.register_api(module)
    msg = str(exc.value)
    assert "api.greet" in msg or "模块级" in msg or "实例" in msg, msg


def test_module_level_function_still_works_after_hardening():
    module = types.ModuleType("good_api")

    @api_method("api.top")
    def top():
        return "ok"

    module.top = top
    b = Bridge()
    b.register_api(module)
    assert b.call("api.top")["data"] == "ok"
