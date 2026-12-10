"""0.2.12 — deployment tools must percent-encode the branch into ONE path segment.

Before 0.2.12, the three deployment tools built their URL path with
``quote(qualified_branch)``, and urllib.parse.quote defaults to
``safe='/'`` — leaving ``/`` UNENCODED. A "qualified" branch like
``feature/x`` therefore produced
``/api/branches/feature/x/pipeline/stage``, i.e. an EXTRA path segment the
server does not expect, so the route never matched (silent 404). The same
default let ``../`` sequences through, which a strict server/router may
normalise into a traversal.

0.2.12 routes every branch through ``_encode_branch()`` which passes
``safe=''`` so ``/`` becomes ``%2F`` and the branch stays one segment.

Each test is a mutation check: revert the 0.2.12 fix in mcp_tools/deployment.py
and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.mcp_tools import deployment


def _capture_path():
    captured = {}

    def _fake_request(server_url, auth_token, method, path, payload=None,
                      timeout=30, parse_json=False):
        captured["method"] = method
        captured["path"] = path
        return "OK"

    return captured, _fake_request


def test_stage_branch_encodes_slash(monkeypatch):
    captured, fake = _capture_path()
    monkeypatch.setattr(deployment._http, "request", fake)
    deployment.stage_branch("https://x", "tok", "feature/x", "msg")
    # The branch must stay ONE path segment: / is %2F, not a literal slash.
    assert captured["path"] == "/api/branches/feature%2Fx/pipeline/stage", \
        captured["path"]


def test_create_prod_pr_encodes_slash(monkeypatch):
    captured, fake = _capture_path()
    monkeypatch.setattr(deployment._http, "request", fake)
    deployment.create_prod_pr("https://x", "tok", "user/branch", "msg")
    assert captured["path"] == "/api/branches/user%2Fbranch/pipeline/prod", \
        captured["path"]


def test_check_pipeline_encodes_slash(monkeypatch):
    captured, fake = _capture_path()
    monkeypatch.setattr(deployment._http, "request", fake)
    deployment.check_pipeline("https://x", "tok", "a/b")
    assert captured["path"] == "/api/branches/a%2Fb/pipeline", captured["path"]


def test_stage_branch_encodes_dotdot(monkeypatch):
    captured, fake = _capture_path()
    monkeypatch.setattr(deployment._http, "request", fake)
    deployment.stage_branch("https://x", "tok", "../evil", "msg")
    # The branch must stay ONE path segment: there must be no literal "/"
    # separating the ".." from the rest, i.e. no path-traversal segment.
    path = captured["path"]
    assert "../" not in path, path
    # The branch lands in one segment between /branches/ and /pipeline.
    segment = path.split("/api/branches/", 1)[1].split("/pipeline", 1)[0]
    assert "/" not in segment, f"branch split across segments: {segment!r}"


def test_simple_branch_name_unchanged(monkeypatch):
    """A simple branch (no separator) must be byte-identical — regression guard."""
    captured, fake = _capture_path()
    monkeypatch.setattr(deployment._http, "request", fake)
    deployment.check_pipeline("https://x", "tok", "main")
    assert captured["path"] == "/api/branches/main/pipeline", captured["path"]