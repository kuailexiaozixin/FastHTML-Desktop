# [vendored from kuailexiaozixin/wesktop (MIT)] Adapted: package renamed wesktop -> fasthtml_desktop.
# Source: https://github.com/kuailexiaozixin/wesktop

"""Filesystem MCP tools scoped to an agent's worktree: read, write, edit, list, and search files with path traversal guard enforcement.

All paths are relative to the worktree root. Traversal outside
the worktree is blocked by _guard_path.
"""

import os
import subprocess
from pathlib import Path

from fasthtml_desktop.mcp_tools._paths import guard_path as _guard_path

# Max file size for reading (1 MB).
_MAX_FILE_SIZE = 1_048_576


def read_file(worktree: str, path: str) -> str:
    """Read a file from the worktree. Path is relative to worktree root."""
    wt = Path(worktree)
    target = _guard_path(wt, path)

    if not target.is_file():
        return f"Error: file not found: {path}"

    size = target.stat().st_size
    if size > _MAX_FILE_SIZE:
        return f"Error: file too large ({size} bytes, max {_MAX_FILE_SIZE})"

    try:
        content = target.read_text(encoding="utf-8", errors="strict")
    except (UnicodeDecodeError, ValueError):
        return f"Error: binary file cannot be read as text: {path}"

    return content


def _atomic_write_text(target: Path, content: str) -> None:
    """Write *content* to *target* atomically (0.2.145).

    tmp sibling + fsync + os.replace: a crash mid-write never leaves a
    truncated file where the old content was. The same discipline the fs plugin
    and json_store apply.
    """
    temporary = target.with_name(target.name + ".part")
    try:
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except BaseException:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise


def write_file(worktree: str, path: str, content: str) -> str:
    """Write content to a file in the worktree. Creates parent dirs as needed."""
    wt = Path(worktree)
    target = _guard_path(wt, path)

    target.parent.mkdir(parents=True, exist_ok=True)
    # 0.2.37：newline="" —— 不做换行翻译。默认 newline=None 在 Windows 上写回时
    # 把 LF 翻成 CRLF：一次「写文件」会把整个文件的行尾改写（同 0.2.23 forge new
    # 修过的缺陷类，这里影响更直接——agent 每次写入都改一遍全文行尾）。
    # 0.2.145：原子写（tmp+fsync+replace），崩溃不截断。
    try:
        _atomic_write_text(target, content)
    except OSError as exc:
        return f"Error: write failed: {exc}"
    return f"Wrote {len(content.encode('utf-8'))} bytes to {path}"


def edit_file(worktree: str, path: str, old_text: str, new_text: str) -> str:
    """Find and replace text in a file. Fails if old_text is not found."""
    wt = Path(worktree)
    target = _guard_path(wt, path)

    if not target.is_file():
        return f"Error: file not found: {path}"
    # 0.2.37：读写都 newline="" —— 字节精确往返（与 0.2.23 同口径）。
    # 旧形 read_text()/write_text() 默认 newline=None：读时 CRLF→LF、写时
    # LF→CRLF（Windows）。实测一次单行替换把 3 个 LF 全变成 CRLF ⇒ 整个文件
    # 在 diff 里每行都变。
    content = target.read_text(encoding="utf-8", newline="")
    if old_text not in content:
        return "Error: old_text not found in file"

    count = content.count(old_text)
    new_content = content.replace(old_text, new_text, 1)
    # 0.2.145：原子写（tmp+fsync+replace），崩溃不截断。
    try:
        _atomic_write_text(target, new_content)
    except OSError as exc:
        return f"Error: write failed: {exc}"

    if count > 1:
        return f"Replaced first occurrence (found {count} total) in {path}"
    return f"Replaced text in {path}"


def list_files(worktree: str, path: str = "") -> str:
    """List directory contents under the worktree.

    Returns one entry per line: 'd <name>' for directories, 'f <name> (<size>)' for files.
    """
    wt = Path(worktree)
    target = _guard_path(wt, path or ".")

    if not target.is_dir():
        return f"Error: not a directory: {path}"

    lines = []
    try:
        entries = sorted(target.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
    except PermissionError:
        return "Error: permission denied"

    for entry in entries:
        name = entry.name
        # Skip hidden dirs but allow .env files.
        if name.startswith(".") and entry.is_dir():
            continue

        rel = str(entry.relative_to(wt.resolve()))
        if entry.is_dir():
            lines.append(f"d {rel}/")
        elif entry.is_file():
            try:
                size = entry.stat().st_size
            except OSError:
                size = 0
            lines.append(f"f {rel} ({size}b)")

    return "\n".join(lines) if lines else "(empty directory)"


def search_files(worktree: str, pattern: str, path: str = "") -> str:
    """Search file contents using ripgrep. Returns matching lines with context."""
    wt = Path(worktree)
    search_dir = _guard_path(wt, path or ".")

    if not search_dir.is_dir():
        return f"Error: not a directory: {path}"

    try:
        result = subprocess.run(
            [
                "rg",
                "--no-heading",
                "--line-number",
                "--color=never",
                "--max-count=50",
                "--max-filesize=1M",
                pattern,
                str(search_dir),
            ],
            capture_output=True,
            text=True,
            timeout=15,
            cwd=str(wt),
        )
    except FileNotFoundError:
        return "Error: ripgrep (rg) not found on PATH"
    except subprocess.TimeoutExpired:
        return "Error: search timed out after 15s"

    if result.returncode == 1:
        return "No matches found."
    if result.returncode != 0:
        return f"Error: rg exited with code {result.returncode}: {result.stderr}"

    # Make paths relative to worktree for readability. Use os.sep so the
    # prefix strip is correct on Windows (backslash) as well as POSIX.
    # 0.2.13: strip only the LEADING prefix of each line. The previous
    # `result.stdout.replace(wt_prefix, "")` also matched the worktree path
    # INSIDE a matched line's content (e.g. a log line printing the absolute
    # path of a sibling file), silently deleting real content from the
    # agent's search result.
    wt_prefix = str(wt.resolve()) + os.sep
    stripped = []
    for line in result.stdout.split("\n"):
        stripped.append(line[len(wt_prefix):] if line.startswith(wt_prefix) else line)
    output = "\n".join(stripped)

    # Truncate if very long.
    lines = output.splitlines()
    if len(lines) > 200:
        return "\n".join(lines[:200]) + f"\n... ({len(lines) - 200} more lines)"
    return output.rstrip()
