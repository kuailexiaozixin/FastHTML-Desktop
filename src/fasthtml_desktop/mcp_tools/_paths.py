# [vendored from kuailexiaozixin/wesktop (MIT)] Adapted: package renamed wesktop -> fasthtml_desktop.
# Source: https://github.com/kuailexiaozixin/wesktop

"""Shared worktree path-traversal guard for the MCP tool modules.

Kept in its own module so both filesystem.py and git.py can reuse the same
logic without one tool module importing another. Pure stdlib, zero internal
dependencies -- consistent with the rest of mcp_tools.
"""

from pathlib import Path


def guard_path(worktree: Path, relative: str) -> Path:
    """Resolve ``relative`` against ``worktree`` and ensure it stays inside.

    Uses ``Path.is_relative_to`` on the fully-resolved paths, which is correct
    on every platform (it compares path components, not string prefixes, so it
    is immune to both the ``'/a/repo2'`` sibling-prefix escape and to
    ``os.sep`` differences on Windows).

    Raises ValueError on any path that escapes the worktree.

    0.2.4: normalizes empty/whitespace/None ``relative`` to the worktree root
    (the same behavior ``list_files`` and ``search_files`` already apply via
    ``path or "."``). Before this, ``guard_path(wt, None)`` raised
    ``TypeError: unsupported operand type(s) for /: 'WindowsPath' and
    'NoneType'`` — an unguarded crash that surfaced as INTERNAL_ERROR at the
    MCP bridge. Now it resolves to the worktree root, consistent with the
    other tools' use of the guard.
    """
    if relative is None or str(relative).strip() == "":
        relative = "."
    resolved = (worktree / relative).resolve()
    worktree_resolved = worktree.resolve()
    if not resolved.is_relative_to(worktree_resolved):
        raise ValueError(f"Path traversal blocked: {relative}")
    return resolved
