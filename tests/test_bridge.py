"""Bridge RPC contract — vendored from PPX, behaviour locked by tests.

Contracts under test (from upstream PPX bridge.py):
  * @api_method marks a method with a namespaced RPC name; register_api finds it.
  * call() dispatches by name, binds params to the signature, JSON-validates result.
  * Every response is {ok, data, error, requestId}; requestId is echoed.
  * Error codes are stable: METHOD_NOT_FOUND / INVALID_PARAMS / INVALID_RESULT / INTERNAL_ERROR.
  * Async methods are resolved behind pywebview's synchronous JS API.
"""

import pytest

from fasthtml_desktop.bridge import Bridge, BridgeError, JavascriptAPI, api_method


class _Api:
    @api_method("demo.greet")
    def greet(self, name: str = "world") -> dict:
        return {"message": f"Hello, {name}"}

    @api_method("demo.add")
    def add(self, a: int, b: int) -> int:
        return a + b

    @api_method("demo.fail")
    def fail(self) -> None:
        raise RuntimeError("boom")

    @api_method("demo.badjson")
    def badjson(self):
        return {"bad": float("nan")}

    def not_exposed(self):
        return "secret"

    @api_method("demo.async")
    async def async_value(self, x: int) -> int:
        return x * 2


@pytest.fixture
def bridge():
    b = Bridge()
    b.register_api(_Api())
    return b


def test_register_api_only_exposes_decorated_methods(bridge):
    assert "demo.greet" in bridge._methods
    assert "not_exposed" not in bridge._methods


def test_api_method_requires_namespace():
    with pytest.raises(ValueError):
        api_method("nonamespaced")


def test_call_success_echoes_request_id(bridge):
    out = bridge.call("demo.greet", {"name": "Loomy"}, "req-42")
    assert out["ok"] is True
    assert out["data"] == {"message": "Hello, Loomy"}
    assert out["error"] is None
    assert out["requestId"] == "req-42"


def test_call_generates_request_id_when_absent(bridge):
    out = bridge.call("demo.greet")
    assert out["ok"] is True
    assert isinstance(out["requestId"], str) and out["requestId"]


def test_call_accepts_positional_params(bridge):
    assert bridge.call("demo.add", [2, 3])["data"] == 5


def test_call_rejects_unknown_method(bridge):
    out = bridge.call("no.such.method")
    assert out["ok"] is False
    assert out["error"]["code"] == "METHOD_NOT_FOUND"


def test_call_rejects_bad_params(bridge):
    out = bridge.call("demo.add", {"a": 1})  # missing b
    assert out["error"]["code"] == "INVALID_PARAMS"


def test_call_rejects_non_json_result(bridge):
    out = bridge.call("demo.badjson")
    assert out["error"]["code"] == "INVALID_RESULT"


def test_internal_error_does_not_leak_traceback(bridge):
    out = bridge.call("demo.fail")
    assert out["error"]["code"] == "INTERNAL_ERROR"
    assert "boom" not in str(out["error"]["message"])


def test_async_method_is_resolved(bridge):
    assert bridge.call("demo.async", {"x": 4})["data"] == 8


def test_javascript_api_is_only_dispatch():
    b = Bridge()
    b.register_api(_Api())
    js = JavascriptAPI(b)
    assert js.call("demo.greet", {"name": "JS"})["data"] == {"message": "Hello, JS"}


def test_duplicate_registration_rejected(bridge):
    with pytest.raises(ValueError):
        bridge.register("demo.greet", lambda: None)
