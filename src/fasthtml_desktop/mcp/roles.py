# [vendored from kuailexiaozixin/wesktop (MIT)] Adapted for FastHTML-Desktop; MIT notice preserved.
# Source: https://github.com/kuailexiaozixin/wesktop
"""Agent role registry (vendored from wesktop mcp.py, MIT).

Roles map to a permission level plus the tool allow-list. Unknown roles fall
back to the least-privileged read-only role.
"""
from __future__ import annotations

from dataclasses import dataclass, field

@dataclass(frozen=True)
class Role:
    name: str
    level: str
    tools: tuple[str, ...] = field(default_factory=tuple)

    def allows(self, tool: str) -> bool:
        return self.level == "everything" or tool in self.tools

ROLES: dict[str, Role] = {
    "implementor": Role("implementor", "read-write",
        ("read_file", "write_file", "edit_file", "list_files", "search_files",
         "git_status", "git_diff", "git_commit", "git_log", "run_tests", "ask_user")),
    "auditor": Role("auditor", "read-only",
        ("read_file", "list_files", "search_files", "git_status", "git_diff",
         "git_log", "run_tests", "ask_user")),
    "reviewer": Role("reviewer", "read-only",
        ("read_file", "list_files", "search_files", "git_diff", "git_log",
         "post_review_comment", "ask_user")),
    "deployer": Role("deployer", "everything", ()),
}
DEFAULT_ROLE = "auditor"

def role(name: str | None) -> Role:
    return ROLES.get(name or "", ROLES[DEFAULT_ROLE])
