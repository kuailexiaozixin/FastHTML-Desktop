# [vendored from kuailexiaozixin/wesktop (MIT)] Adapted: package renamed wesktop -> fasthtml_desktop.
# Source: https://github.com/kuailexiaozixin/wesktop

"""Deployment MCP tools that delegate staging, production PR creation, and pipeline status checks to the wesktop server API."""

from urllib.parse import quote

from fasthtml_desktop.mcp_tools import _http


def _encode_branch(qualified_branch: str) -> str:
    """Percent-encode a branch name into ONE URL path segment.

    0.2.12: ``quote(s)`` defaults to ``safe='/'``, which leaves ``/`` unencoded.
    A qualified branch like ``feature/x`` therefore produced
    ``/api/branches/feature/x/pipeline/stage`` — an EXTRA path segment the
    server does not expect, so the 404'd route never matched. Passing
    ``safe=''`` encodes ``/`` as ``%2F`` and keeps the branch a single segment.
    """
    return quote(str(qualified_branch), safe="")


def stage_branch(
    server_url: str,
    auth_token: str,
    qualified_branch: str,
    message: str,
) -> str:
    """Trigger staging merge for a branch via a server API."""
    path = f"/api/branches/{_encode_branch(qualified_branch)}/pipeline/stage"
    return _http.request(server_url, auth_token, "POST", path, {"message": message}, parse_json=False)


def create_prod_pr(
    server_url: str,
    auth_token: str,
    qualified_branch: str,
    message: str,
) -> str:
    """Create a production PR for a branch via a server API."""
    path = f"/api/branches/{_encode_branch(qualified_branch)}/pipeline/prod"
    return _http.request(server_url, auth_token, "POST", path, {"message": message}, parse_json=False)


def check_pipeline(
    server_url: str,
    auth_token: str,
    qualified_branch: str,
) -> str:
    """Check pipeline status for a branch via a server API."""
    path = f"/api/branches/{_encode_branch(qualified_branch)}/pipeline"
    return _http.request(server_url, auth_token, "GET", path, parse_json=False)
