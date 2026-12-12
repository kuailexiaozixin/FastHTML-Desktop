"""0.2.69 — the sixth official plugin: an HTTP client (Tauri http parity).

Before 0.2.69 the app's JavaScript had no outbound-request capability: an app
needing to talk to its own backend had to hand-roll a Python round-trip through
a business @api_method. Tauri ships tauri-plugin-http for exactly this.

HttpPlugin is stdlib-only (urllib) and scope-guarded:
  * default DENY: no scope configured -> every request refused;
  * out-of-scope -> refused BEFORE any transport (opener never called);
  * prefix matching is boundary-aware (api.example.com does not match
    api.example.com.evil.com);
  * 4xx/5xx are RESPONSES (status returned), transport failures are HTTP_FAILED.

The opener is injected, so no test touches the network.

Each test is a mutation check: revert the 0.2.69 change and this file goes red.
"""
from __future__ import annotations

import urllib.error
import urllib.request

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import HttpPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="HTTP"\nslug="httpt"\nversion="1.0.0"\n'
        'identifier="com.x.httpt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakeResponse:
    def __init__(self, body=b"ok", status=200, headers=None):
        self._body = body
        self.status = status
        self.headers = headers or _Headers({"Content-Type": "text/plain"})

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Headers(dict):
    def items(self):
        return super().items()


class _Recorder:
    """An opener that records calls and returns canned responses."""
    def __init__(self, response=None, error=None):
        self.calls: list[tuple] = []
        self._response = response if response is not None else _FakeResponse()
        self._error = error

    def __call__(self, request, timeout=None):
        self.calls.append((request, timeout))
        if self._error is not None:
            raise self._error
        return self._response


def _app(settings, opener, scope=("https://api.example.com",)):
    return Application(settings, plugins=[HttpPlugin(scope=list(scope), opener=opener)])


def _call(app, **kw):
    return app.bridge.call("http.request", kw)


# --- happy paths -------------------------------------------------------------------

def test_get_round_trip(settings):
    rec = _Recorder(_FakeResponse(b"hello world", status=200))
    app = _app(settings, rec)
    res = _call(app, method="GET", url="https://api.example.com/v1/users")
    assert res["ok"], res
    assert res["data"]["status"] == 200
    assert res["data"]["body"] == "hello world"
    assert res["data"]["headers"] == {"Content-Type": "text/plain"}
    # the request carries the right method/url
    req, timeout = rec.calls[0]
    assert req.get_method() == "GET"
    assert req.full_url == "https://api.example.com/v1/users"
    assert timeout == 10.0          # default timeout


def test_post_sends_bytes_body_and_headers(settings):
    rec = _Recorder(_FakeResponse(b"created", status=201))
    app = _app(settings, rec)
    res = _call(app, method="POST", url="https://api.example.com/v1/items",
                headers={"X-Token": "secret"}, body="{\"a\": 1}")
    assert res["ok"] and res["data"]["status"] == 201, res
    req, _t = rec.calls[0]
    assert req.data == b'{"a": 1}'
    assert req.get_header("X-token") == "secret"


def test_custom_timeout_is_passed_through(settings):
    rec = _Recorder()
    app = _app(settings, rec)
    _call(app, method="GET", url="https://api.example.com/x", timeoutS=3)
    assert rec.calls[0][1] == 3.0


def test_http_error_status_is_a_response_not_an_exception(settings):
    """A 404 returns {status: 404} — it is not an RPC error."""
    err = urllib.error.HTTPError(
        "https://api.example.com/missing", 404, "Not Found",
        _Headers({}), None)
    err.read = lambda: b"not here"
    rec = _Recorder(error=err)
    app = _app(settings, rec)
    res = _call(app, method="GET", url="https://api.example.com/missing")
    assert res["ok"], res
    assert res["data"]["status"] == 404
    assert res["data"]["body"] == "not here"


def test_transport_failure_is_http_failed(settings):
    rec = _Recorder(error=urllib.error.URLError("dns boom"))
    app = _app(settings, rec)
    res = _call(app, method="GET", url="https://api.example.com/x")
    assert res["ok"] is False
    assert res["error"]["code"] == "HTTP_FAILED", res["error"]
    assert "dns boom" in res["error"]["message"], res["error"]


# --- scope enforcement -----------------------------------------------------------------

def test_no_scope_refuses_everything(settings):
    rec = _Recorder()
    app = _app(settings, rec, scope=())
    res = _call(app, method="GET", url="https://api.example.com/x")
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    # the message names the FIX (declare a scope), not merely "out of scope"
    assert "未配置 scope" in res["error"]["message"], res["error"]
    assert "默认拒绝全部" in res["error"]["message"], res["error"]
    assert rec.calls == [], "no transport may happen without a scope"


def test_out_of_scope_url_is_refused_before_transport(settings):
    rec = _Recorder()
    app = _app(settings, rec)
    res = _call(app, method="GET", url="https://evil.example.com/steal")
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert rec.calls == []


def test_prefix_suffix_attack_is_not_in_scope(settings):
    """api.example.com must not match api.example.com.evil.com."""
    rec = _Recorder()
    app = _app(settings, rec)
    res = _call(app, method="GET", url="https://api.example.com.evil.com/x")
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert rec.calls == []


def test_scope_boundary_variants(settings):
    rec = _Recorder()
    app = _app(settings, rec)
    for ok_url in (
        "https://api.example.com",
        "https://api.example.com/",
        "https://api.example.com/v1?a=1",
        "https://api.example.com#frag",
        "HTTPS://API.EXAMPLE.COM/V1",   # scheme/host case-insensitive
    ):
        rec.calls.clear()
        res = _call(app, method="GET", url=ok_url)
        assert res["ok"], (ok_url, res)


def test_subpath_prefix_scope(settings):
    rec = _Recorder()
    app = _app(settings, rec, scope=("https://api.example.com/v2",))
    assert _call(app, method="GET", url="https://api.example.com/v2/users")["ok"] is True
    assert _call(app, method="GET", url="https://api.example.com/v1/users")["ok"] is False
    assert len(rec.calls) == 1


# --- validation ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad", ["FETCH", "", None, 42])
def test_bad_method_is_invalid_params(settings, bad):
    rec = _Recorder()
    app = _app(settings, rec)
    res = _call(app, method=bad, url="https://api.example.com/x")
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "method" in res["error"]["message"], res["error"]
    assert rec.calls == []


@pytest.mark.parametrize("bad_url", [
    "ftp://api.example.com/x", "/relative/path", "api.example.com/x", "", None,
    "https:///no-host",
])
def test_bad_url_is_invalid_params(settings, bad_url):
    rec = _Recorder()
    app = _app(settings, rec)
    res = _call(app, method="GET", url=bad_url)
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (bad_url, res)
    assert "url" in res["error"]["message"], res["error"]
    assert rec.calls == []


def test_bad_body_type_is_invalid_params(settings):
    rec = _Recorder()
    app = _app(settings, rec)
    res = _call(app, method="POST", url="https://api.example.com/x", body={"a": 1})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "body" in res["error"]["message"], res["error"]
    assert rec.calls == []


def test_bad_headers_are_invalid_params(settings):
    rec = _Recorder()
    app = _app(settings, rec)
    for bad in (["not-a-map"], {"X": 5}, {5: "x"}):
        rec.calls.clear()
        res = _call(app, method="GET", url="https://api.example.com/x", headers=bad)
        assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (bad, res)
        assert rec.calls == []


@pytest.mark.parametrize("bad_timeout", [0, -1, 31, "soon", True])
def test_bad_timeout_is_invalid_params(settings, bad_timeout):
    rec = _Recorder()
    app = _app(settings, rec)
    res = _call(app, method="GET", url="https://api.example.com/x", timeoutS=bad_timeout)
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (bad_timeout, res)
    assert "timeoutS" in res["error"]["message"], res["error"]
    assert rec.calls == []


def test_method_is_case_insensitive(settings):
    rec = _Recorder()
    app = _app(settings, rec)
    assert _call(app, method="get", url="https://api.example.com/x")["ok"] is True
    assert rec.calls[0][0].get_method() == "GET"


# --- capability + gating ---------------------------------------------------------------------

def test_capability_reports_scope(settings):
    app = _app(settings, _Recorder())
    cap = app.bridge.call("http.capability")
    assert cap["ok"] and cap["data"]["available"] is True, cap
    assert cap["data"]["scoped"] is True
    assert cap["data"]["scope"] == ["https://api.example.com"]


def test_capability_reports_unscoped(settings):
    app = _app(settings, _Recorder(), scope=())
    cap = app.bridge.call("http.capability")
    assert cap["data"]["scoped"] is False


def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[HttpPlugin(scope=["https://api.example.com"])],
                      core_api=[])
    res = app.bridge.call("http.request", {"method": "GET", "url": "https://api.example.com/x"})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings):
    rec = _Recorder()
    app = Application(settings, plugins=[HttpPlugin(scope=["https://api.example.com"], opener=rec)],
                      core_api=["http"])
    assert app.bridge.call("http.capability")["ok"] is True


def test_per_window_narrowing_hides_the_plugin(settings):
    rec = _Recorder()
    app = _app(settings, rec)
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("http.capability", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("http.capability", window="main")["ok"] is True


def test_plugin_is_exported_and_commands_registered(settings):
    from fasthtml_desktop.plugins import HttpPlugin as Exported
    assert Exported is HttpPlugin
    app = _app(settings, _Recorder())
    assert "http" in app.plugin_names
    assert {"http.request", "http.capability"} <= set(app.bridge.methods)