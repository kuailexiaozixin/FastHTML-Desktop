"""0.2.151 — http responses are capped (no unbounded JSON-RPC bodies).

``http.request`` read the ENTIRE response body: a scoped API that returns a
large payload put an unbounded string into ONE JSON-RPC response — the same
shape process.run had before 0.2.147 and the fs reads already cap. The
transport validates scope, method and timeout before any network activity,
but the RESPONSE side had no bound at all.

Pinned: a body over the cap is truncated and marked honestly; a small body
is byte-identical; the status/headers ride along unchanged.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import HttpPlugin
from fasthtml_desktop.settings import Settings
from fasthtml_desktop.plugins.http_plugin import MAX_RESPONSE_BYTES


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


class _Headers(dict):
    def items(self):
        return super().items()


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


class _Recorder:
    def __init__(self, response):
        self.calls: list = []
        self._response = response

    def __call__(self, request, timeout=None):
        self.calls.append((request, timeout))
        return self._response


def _app(settings, response):
    return Application(settings, plugins=[
        HttpPlugin(scope=["https://api.example.com"], opener=_Recorder(response))])


def _call(app, **kw):
    return app.bridge.call("http.request", kw)


def test_small_body_is_byte_identical(settings):
    res = _call(_app(settings, _FakeResponse(b"hello world")), method="GET",
                url="https://api.example.com/x")
    assert res["ok"], res
    assert res["data"]["body"] == "hello world", res


def test_huge_body_is_capped_and_marked(settings):
    huge = b"x" * (MAX_RESPONSE_BYTES + 1)
    res = _call(_app(settings, _FakeResponse(huge)), method="GET",
                url="https://api.example.com/x")
    assert res["ok"], res
    body = res["data"]["body"]
    assert body != huge.decode("utf-8", "replace"), "body must be truncated"
    assert "截断" in body, body[-120:]
    # the capped body is roughly cap + marker — far smaller than any
    # multi-MB payload the renderer could otherwise force into one response
    assert len(body) < MAX_RESPONSE_BYTES + 200, len(body)


def test_status_and_headers_ride_along(settings):
    res = _call(_app(settings, _FakeResponse(b"y" * (MAX_RESPONSE_BYTES + 1))),
                method="GET", url="https://api.example.com/x")
    assert res["data"]["status"] == 200, res
    assert res["data"]["headers"] == {"Content-Type": "text/plain"}, res
