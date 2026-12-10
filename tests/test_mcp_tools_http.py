"""MCP HTTP-delegating tools contract — parity with wesktop tests/test_mcp_tools.py's
deployment/review/testing/ask_user cases. We intercept _http.request (no network)
and assert URL/payload/timeout contracts.
"""
import pytest

from fasthtml_desktop.mcp_tools import deployment, review, testing, ask_user


def test_stage_branch_sends_post_payload(monkeypatch):
    seen = {}
    def fake(server, token, method, path, payload=None, **kw):
        seen.update(method=method, path=path, payload=payload, parse_json=kw.get("parse_json"))
        return "ok"
    monkeypatch.setattr(deployment._http, "request", fake)
    assert deployment.stage_branch("http://x", "tok", "feature/a b", "msg") == "ok"
    assert seen["method"] == "POST"
    # 0.2.12：分支名必须是单个路径段——"/" 编码为 %2F（safe=""）。
    # 旧版 quote() 默认 safe='/' 会把 "feature/a b" 拆成两段路径（下游 404），
    # 见 tests/test_deployment_path_encoding.py 与 CHANGELOG 0.2.12。
    assert seen["path"] == "/api/branches/feature%2Fa%20b/pipeline/stage", seen["path"]
    assert seen["payload"] == {"message": "msg"}


def test_create_prod_pr_path(monkeypatch):
    monkeypatch.setattr(deployment._http, "request", lambda *a, **k: "ok" if "/pipeline/prod" in a[3] else "bad")
    assert deployment.create_prod_pr("http://x", "tok", "main", "m") == "ok"


def test_check_pipeline_is_get_no_body(monkeypatch):
    seen = {}
    def fake(server, token, method, path, payload=None, **kw):
        seen.update(method=method, payload=payload); return "ok"
    monkeypatch.setattr(deployment._http, "request", fake)
    deployment.check_pipeline("http://x", "tok", "main")
    assert seen["method"] == "GET" and seen["payload"] is None


def test_post_review_comment_payload(monkeypatch):
    seen = {}
    def fake(server, token, method, path, payload=None, **kw):
        seen.update(path=path, payload=payload); return "ok"
    monkeypatch.setattr(review._http, "request", fake)
    review.post_review_comment("http://x", "tok", "a.py", 10, "fix")
    assert seen["path"] == "/api/review/comment"
    assert seen["payload"] == {"file": "a.py", "line": 10, "body": "fix"}


def test_run_tests_payload_filters(monkeypatch):
    seen = {}
    def fake(server, token, method, path, payload=None, **kw):
        seen.update(path=path, payload=payload); return "ok"
    monkeypatch.setattr(testing._http, "request", fake)
    testing.run_tests("http://x", "tok", suite="unit", pattern="test_a")
    assert seen["path"] == "/api/tests/run"
    assert seen["payload"] == {"suite": "unit", "pattern": "test_a"}


def test_run_tests_empty_payload(monkeypatch):
    seen = {}
    def fake(server, token, method, path, payload=None, **kw):
        seen["payload"] = payload; return "ok"
    monkeypatch.setattr(testing._http, "request", fake)
    testing.run_tests("http://x", "tok")
    assert seen["payload"] == {}


def test_ask_user_polls_until_answered(monkeypatch):
    responses = [
        {"id": "q1"},
        {"status": "pending"},
        {"status": "answered", "answer": "yes"},
    ]
    it = iter(responses)
    monkeypatch.setattr(ask_user._http, "request", lambda *a, **k: next(it))
    monkeypatch.setattr(ask_user.time, "sleep", lambda *a: None)
    out = ask_user.ask_user("http://x", "tok", "s", "br", "viewer", "ok?", poll_timeout_seconds=10)
    assert out == "yes"


def test_ask_user_no_id(monkeypatch):
    monkeypatch.setattr(ask_user._http, "request", lambda *a, **k: {})
    out = ask_user.ask_user("http://x", "tok", "s", "br", "viewer", "ok?")
    assert "no question id" in out


def test_ask_user_timeout(monkeypatch):
    monkeypatch.setattr(ask_user._http, "request",
                        lambda *a, **k: {"id": "q"} if a[2] == "POST" else {"status": "pending"})
    monkeypatch.setattr(ask_user.time, "sleep", lambda *a: None)
    monkeypatch.setattr(ask_user.time, "monotonic", iter([0, 0, 100]).__next__)
    out = ask_user.ask_user("http://x", "tok", "s", "br", "viewer", "ok?", poll_timeout_seconds=1)
    assert "timed out" in out
