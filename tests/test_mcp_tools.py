"""MCP tool implementations contract — vendored from wesktop mcp_tools (MIT).

Contract: the tool names referenced in ROLES (read_file / git_status / ...) must
have real, importable implementations scoped to a worktree and guarded against
path traversal. Before the vendoring these modules did not exist -> RED.
"""

import pytest

from fasthtml_desktop.mcp_tools import _paths, filesystem, git, _http, ask_user, deployment, review, testing


# --- _paths.guard_path ------------------------------------------------------

def test_guard_path_allows_inside(tmp_path):
    assert _paths.guard_path(tmp_path, "a/b.txt") == (tmp_path / "a" / "b.txt").resolve()


def test_guard_path_blocks_traversal(tmp_path):
    with pytest.raises(ValueError, match="traversal"):
        _paths.guard_path(tmp_path, "../escape.txt")


# --- filesystem -------------------------------------------------------------

def test_filesystem_read_write_edit_list(tmp_path):
    assert "Wrote" in filesystem.write_file(str(tmp_path), "a.txt", "hello world")
    assert filesystem.read_file(str(tmp_path), "a.txt") == "hello world"
    assert "Replaced" in filesystem.edit_file(str(tmp_path), "a.txt", "world", "forge")
    assert filesystem.read_file(str(tmp_path), "a.txt") == "hello forge"
    listing = filesystem.list_files(str(tmp_path))
    assert "a.txt" in listing


def test_filesystem_read_missing_returns_error(tmp_path):
    assert "not found" in filesystem.read_file(str(tmp_path), "missing.txt")


def test_filesystem_write_blocks_traversal(tmp_path):
    with pytest.raises(ValueError, match="traversal"):
        filesystem.write_file(str(tmp_path), "../evil.txt", "x")


def test_filesystem_read_rejects_binary(tmp_path):
    (tmp_path / "b.bin").write_bytes(b"\x00\xff")
    assert "binary" in filesystem.read_file(str(tmp_path), "b.bin")


# --- git --------------------------------------------------------------------

def test_git_status_clean_repo(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    out = git.git_status(str(tmp_path))
    assert "clean" in out or out == ""


def test_git_commit_and_log(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@t.t"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, check=True)
    (tmp_path / "x.txt").write_text("x", encoding="utf-8")
    out = git.git_commit(str(tmp_path), "initial")
    assert "initial" in out or "files changed" in out
    assert "initial" in git.git_log(str(tmp_path))


# --- _http (pure error translation, no network) -----------------------------

def test_http_request_translates_url_error(monkeypatch):
    import urllib.error
    def boom(*a, **k):
        raise urllib.error.URLError("offline")
    monkeypatch.setattr(_http.urllib.request, "urlopen", boom)
    out = _http.request("http://x", "tok", "GET", "/p", parse_json=False)
    assert out.startswith("Error:")


def test_http_parse_json_propagates(monkeypatch):
    import urllib.error
    def boom(*a, **k):
        raise urllib.error.HTTPError("http://x", 500, "err", {}, None)
    monkeypatch.setattr(_http.urllib.request, "urlopen", boom)
    with pytest.raises(urllib.error.HTTPError):
        _http.request("http://x", "tok", "GET", "/p", parse_json=True)
