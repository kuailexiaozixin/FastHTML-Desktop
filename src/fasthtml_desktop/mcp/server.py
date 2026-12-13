"""FastMCP server exposure for FastHTML-Desktop applications.

[composed from fastmcp skill + wesktop mcp.py roles] Exposes BOTH business
@api_method methods AND the vendored wesktop mcp_tools built-ins, filtered by
the wesktop-derived role registry.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any, Callable

from .roles import role as resolve_role

# 0.2.65: the vendored tool modules are now ordinary tool plugins
# (mcp/tools_plugin.py); this module only composes them into a server.
# The import stays lazy via collect_mcp_tools so a build without the MCP
# extra never pulls the tool modules in.
_BUILTIN_MODULES: tuple[str, ...] = ()  # kept for back-compat introspection

# _BUILTIN_TOOL_NAMES retained for introspection/tests; the authoritative
# tool set is now defined by the tool plugins in tools_plugin.py.
_BUILTIN_TOOL_NAMES = {
    "filesystem": ("read_file", "write_file", "edit_file", "list_files", "search_files"),
    "git": ("git_status", "git_diff", "git_commit", "git_log"),
    "ask_user": ("ask_user",),
    "deployment": ("stage_branch", "create_prod_pr", "check_pipeline"),
    "review": ("post_review_comment",),
    "testing": ("run_tests",),
}


def _tool_name(rpc_name: str) -> str:
    return re.sub(r"[^0-9A-Za-z_]", "_", rpc_name)


def _builtin_tools() -> dict[str, Callable[..., Any]]:
    """Collect the vendored mcp_tools callables, keyed by their ROLES name.

    0.2.65: now a thin delegate to the tool-plugin collection
    (``collect_mcp_tools()``) — the six vendored tool modules are plugins.
    """
    from .tools_plugin import collect_mcp_tools

    return collect_mcp_tools()


def build_mcp_server(settings: Any, methods: Mapping[str, Callable[..., Any]], *, role: str | None = None, plugins: Any = None) -> Any:
    """Create a FastMCP server exposing business methods AND built-in tools.

    Business ``methods`` come from registered @api_method functions; built-in
    tools come from the vendored wesktop ``mcp_tools`` modules. Both are
    filtered by the role's tool allow-list (wesktop ROLES registry):
    ``everything`` (deployer) sees all, others see only their allow-listed tools.
    Tools are built via ``Tool.from_function`` so each keeps its real typed
    signature (FastMCP 4.x rejects ``**kwargs``-only wrappers).

    0.2.65: the tool surface is now plugin-driven. ``plugins=None`` (the
    default) uses the builtins plus any registered third-party tool plugins;
    an explicit list REPLACES the tool plugin set (a caller who wants exactly
    one tool module passes exactly one plugin).
    """
    try:
        from fastmcp import FastMCP
        from fastmcp.tools import Tool
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("FastMCP 未安装；本框架尚未发布 PyPI，请从源码安装：pip install -e \".[mcp]\"") from exc

    server = FastMCP(settings.project.name)
    active = resolve_role(role)

    # Built-in tools (vendored from wesktop) + business @api_method methods.
    from .tools_plugin import collect_mcp_tools

    all_tools = collect_mcp_tools(plugins)
    all_tools.update(methods)

    sanitized_owners: dict[str, str] = {}
    for tool_name, fn in all_tools.items():
        allowed = active.level == "everything" or active.allows(tool_name) or active.allows(_tool_name(tool_name))
        if not allowed:
            continue
        # 0.2.149: sanitized-name collisions (user.greet vs user_greet; a
        # business git.status vs the built-in git_status) must fail by name —
        # FastMCP otherwise warns and silently keeps one of them.
        sanitized = _tool_name(tool_name)
        if sanitized in sanitized_owners:
            raise ValueError(
                f"MCP 工具名冲突: {sanitized_owners[sanitized]!r} 与 {tool_name!r} "
                f"净化为同一工具名 {sanitized!r}"
                "（静默顶替会让其中之一消失，已拒绝）"
            )
        sanitized_owners[sanitized] = tool_name
        tool = Tool.from_function(
            fn,
            name=sanitized,
            description=fn.__doc__ or f"FastHTML-Desktop tool: {tool_name}",
        )
        server.add_tool(tool)

    return server
