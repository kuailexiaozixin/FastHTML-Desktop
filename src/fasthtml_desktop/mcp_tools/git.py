# [vendored from kuailexiaozixin/wesktop (MIT)] Adapted: package renamed wesktop -> fasthtml_desktop.
# Source: https://github.com/kuailexiaozixin/wesktop

"""Git MCP tools scoped to an agent's worktree: status, diff, commit, and log commands with timeout enforcement and -C path isolation.

All commands run with -C <worktree> and have timeouts.
"""

import subprocess
from pathlib import Path

from fasthtml_desktop.mcp_tools._paths import guard_path


def _run(worktree: str, *args: str, timeout: int = 30) -> tuple[str, str, int]:
    """Run a git command in the worktree with a timeout.

    Returns (stdout, stderr, returncode). Never raises on git failure.
    """
    try:
        result = subprocess.run(
            ["git", "-C", worktree, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result.stdout.rstrip("\n"), result.stderr.rstrip("\n"), result.returncode
    except subprocess.TimeoutExpired:
        return "", "git command timed out", 1
    except OSError as e:
        return "", str(e), 1


def git_status(worktree: str) -> str:
    """Show working tree status (porcelain format)."""
    stdout, stderr, rc = _run(worktree, "status", "--porcelain")
    if rc != 0:
        return f"Error: {stderr}"
    return stdout or "(clean working tree)"


def git_diff(worktree: str, path: str = "") -> str:
    """Show unstaged changes. Optionally limited to a specific file path."""
    args = ["diff"]
    if path:
        # Guard: resolve and verify path is under worktree.
        try:
            guard_path(Path(worktree), path)
        except ValueError:
            return "Error: path traversal blocked"
        args.append("--")
        args.append(path)
    stdout, stderr, rc = _run(worktree, *args)
    if rc != 0:
        return f"Error: {stderr}"
    return stdout or "(no unstaged changes)"


def git_commit(worktree: str, message: str) -> str:
    """Stage all changes and commit with the given message.

    0.2.18: validate the message BEFORE staging. The old order ran
    ``git add -A`` first and only then ``git commit -m <message>``, so a call
    with an empty / non-string message staged the whole worktree and then
    failed the commit — leaving a dirty index as a side effect of invalid
    input. A non-string message also reached subprocess as an argv element and
    raised TypeError instead of a diagnosable error.
    """
    if not isinstance(message, str) or not message.strip():
        return "Error: commit message must be a non-empty string"
    # Stage everything.
    _, stderr, rc = _run(worktree, "add", "-A")
    if rc != 0:
        return f"Error staging: {stderr}"

    # Commit.
    stdout, stderr, rc = _run(worktree, "commit", "-m", message)
    if rc != 0:
        # "nothing to commit" is rc=1 but not an error.
        if "nothing to commit" in stderr or "nothing to commit" in stdout:
            return "Nothing to commit (working tree clean)."
        return f"Error committing: {stderr}"

    return stdout


def git_log(worktree: str, count: int = 20) -> str:
    """Show recent commit log (oneline format).

    0.2.35: *count* is validated before use. The old `max(1, min(count, 100))`
    crashed with a raw TypeError for the MCP-shaped inputs an agent actually
    sends — `count="20"` (a JSON string) and `count=None` — and silently
    clamped `True` to 1 (bool is an int subclass, but a boolean is not a
    count). A non-numeric value now returns a diagnosable "Error: ..." string
    like the rest of the tool surface, instead of a traceback.
    """
    if isinstance(count, bool):
        # bool is an int subclass, but a boolean is not a count — reject it
        # rather than silently coercing False -> 0 -> clamped 1.
        return "Error: count must be an integer"
    if not isinstance(count, int):
        # Tolerate the common "20" / 20.0 / " 20 " shapes rather than failing.
        try:
            coerced = int(count.strip()) if isinstance(count, str) else int(count)
        except (TypeError, ValueError):
            return "Error: count must be an integer"
        count = coerced
    # Clamp count to a reasonable range.
    n = max(1, min(count, 100))
    stdout, stderr, rc = _run(worktree, "log", "--oneline", f"-{n}")
    if rc != 0:
        return f"Error: {stderr}"
    return stdout or "(no commits)"
