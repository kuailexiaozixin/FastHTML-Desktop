"""Functional tests — verify features actually DO their job with real side effects.

Distinct from API/UI/contract tests: these exercise real processes, real files,
real git repos, and real security boundaries. Focus on behaviors the older unit
tests did NOT cover:
  - InstanceLock cross-process mutual exclusion (real subprocesses).
  - search_files (ripgrep) content search with relative paths + no-match.
  - Path-traversal security: blocked reads AND no writes escaping the worktree.
  - git tools on a real repo (status/diff after modify).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from fasthtml_desktop.instance import InstanceAlreadyRunning, InstanceLock
from fasthtml_desktop.mcp_tools import filesystem as fs
from fasthtml_desktop.mcp_tools import git as git_tools

RG = shutil.which("rg")
GIT = shutil.which("git")


def _py(env_extra=None):
    return {
        **os.environ,
        "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
        **(env_extra or {}),
    }


# ---------------------------- 1. Cross-process instance lock ------------------

def test_instance_lock_cross_process_mutual_exclusion(tmp_path):
    """A real second process must be rejected while the first holds the lock."""
    lock = tmp_path / ".instance.lock"
    hold_code = (
        "import sys,time;from pathlib import Path;"
        "from fasthtml_desktop.instance import InstanceLock;"
        "l=InstanceLock(Path(sys.argv[1]));l.acquire();print('ACQUIRED',flush=True);"
        "time.sleep(4);l.release()"
    )
    contender_code = (
        "import sys;from pathlib import Path;"
        "from fasthtml_desktop.instance import InstanceLock,InstanceAlreadyRunning;"
        "l=InstanceLock(Path(sys.argv[1]));\n"
        "try:\n l.acquire();print('WRONGLY_ACQUIRED')\n"
        "except InstanceAlreadyRunning:\n print('CORRECTLY_REJECTED')\n"
    )
    holder = subprocess.Popen(
        [sys.executable, "-c", hold_code, str(lock)], env=_py(),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        # Wait until holder actually acquired (bounded poll on its stdout).
        line = holder.stdout.readline().strip()
        assert line == "ACQUIRED", line
        contender = subprocess.run(
            [sys.executable, "-c", contender_code, str(lock)], env=_py(),
            capture_output=True, text=True, timeout=15,
        )
        assert contender.stdout.strip() == "CORRECTLY_REJECTED", (
            f"{contender.stdout}\n{contender.stderr}"
        )
    finally:
        holder.terminate()
        try:
            holder.wait(timeout=10)
        except subprocess.TimeoutExpired:
            holder.kill()

    # After the lock file's owner exits, a fresh process can acquire it.
    reacquire = subprocess.run(
        [sys.executable, "-c",
         "import sys;from pathlib import Path;from fasthtml_desktop.instance import InstanceLock;"
         "l=InstanceLock(Path(sys.argv[1]));l.acquire();print('REACQUIRED');l.release()",
         str(lock)],
        env=_py(), capture_output=True, text=True, timeout=15,
    )
    assert reacquire.stdout.strip() == "REACQUIRED", reacquire.stderr


# ---------------------------- 2. search_files (ripgrep) -----------------------

@pytest.mark.skipif(not RG, reason="ripgrep not on PATH")
def test_search_files_finds_content_with_relative_path(tmp_path):
    (tmp_path / "a.py").write_text('password = "secret123"\nfoo = 1\n', encoding="utf-8")
    (tmp_path / "b.txt").write_text("nothing here\n", encoding="utf-8")
    out = fs.search_files(str(tmp_path), "password")
    assert "a.py:1" in out
    assert "secret123" in out
    # Paths are relative to the worktree, not absolute.
    assert str(tmp_path) not in out


@pytest.mark.skipif(not RG, reason="ripgrep not on PATH")
def test_search_files_no_match_message(tmp_path):
    (tmp_path / "a.txt").write_text("hello\n", encoding="utf-8")
    assert fs.search_files(str(tmp_path), "ZZZZNOMATCH") == "No matches found."


# ---------------------------- 3. Security boundary ----------------------------

def test_traversal_blocked_and_no_write_escapes_worktree(tmp_path):
    """Even a write attempt must not create/modify a file outside the worktree."""
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("ORIGINAL", encoding="utf-8")

    with pytest.raises(ValueError):
        fs.write_file(str(worktree), "../outside.txt", "HACKED")
    # The outside file is untouched and no file was created above the worktree.
    assert outside.read_text(encoding="utf-8") == "ORIGINAL"


def test_traversal_read_cannot_leak_outside_file(tmp_path):
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    (tmp_path / "secret.txt").write_text("TOP SECRET", encoding="utf-8")
    with pytest.raises(ValueError):
        fs.read_file(str(worktree), "../secret.txt")
    # Absolute path escape also blocked.
    with pytest.raises(ValueError):
        fs.read_file(str(worktree), str(tmp_path / "secret.txt"))


# ---------------------------- 4. git tools on a real repo ---------------------

@pytest.mark.skipif(not GIT, reason="git not on PATH")
def test_git_tools_status_commit_diff_log(tmp_path):
    subprocess.run([GIT, "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run([GIT, "config", "user.email", "qa@test.local"], cwd=tmp_path, check=True)
    subprocess.run([GIT, "config", "user.name", "QA"], cwd=tmp_path, check=True)
    f = tmp_path / "a.txt"
    f.write_text("line1\nline2\n", encoding="utf-8")
    subprocess.run([GIT, "add", "a.txt"], cwd=tmp_path, check=True)

    assert "a.txt" in git_tools.git_status(str(tmp_path))
    committed = git_tools.git_commit(str(tmp_path), "init commit")
    assert "init commit" in committed
    assert "init commit" in git_tools.git_log(str(tmp_path), 3)

    f.write_text("line1\nchanged\n", encoding="utf-8")
    diff = git_tools.git_diff(str(tmp_path), "a.txt")
    assert "changed" in diff and "line2" in diff
    assert "M a.txt" in git_tools.git_status(str(tmp_path))


# ---------------------------- 5. Storage persistence & atomicity --------------

def test_storage_survives_new_instance_restart(tmp_path):
    """A fresh JsonStorage instance (simulating app restart) reads prior data."""
    from fasthtml_desktop.storage import JsonStorage

    path = tmp_path / "data" / "store.json"
    first = JsonStorage(path)
    first.initialize()
    assert first.set("user", {"name": "Alice", "n": 3}) is True
    assert first.set("theme", "dark") is True

    # Brand-new instance, no shared in-memory state.
    second = JsonStorage(path)
    assert second.get("user") == {"name": "Alice", "n": 3}
    assert second.get("theme") == "dark"
    assert second.get("missing", "default") == "default"
    assert second.delete("theme") is True
    assert second.get("theme") is None


def test_storage_writes_valid_json_without_part_residue(tmp_path):
    """Atomic write: final file is valid JSON and no .part temp file lingers."""
    import json
    from fasthtml_desktop.storage import JsonStorage

    path = tmp_path / "store.json"
    store = JsonStorage(path)
    store.initialize()
    for i in range(20):
        store.set(f"k{i}", {"v": i})

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["k19"] == {"v": 19}
    assert len(data) == 20
    assert not path.with_suffix(".json.part").exists()
