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

# Built-in tool modules vendored from wesktop (MIT) — names match ROLES.
_BUILTIN_MODULES = (
    "filesystem", "git", "ask_user", "deployment", "review", "testing",
)

# Public callables that are real tools (exclude private helpers like _run/_guard_path/request).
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
    """Collect the vendored mcp_tools callables, keyed by their ROLES name."""
    import importlib

    result: dict[str, Callable[..., Any]] = {}
    for mod_name in _BUILTIN_MODULES:
        mod = importlib.import_module(f".{mod_name}", "fasthtml_desktop.mcp_tools")
        for fn_name in _BUILTIN_TOOL_NAMES[mod_name]:
            fn = getattr(mod, fn_name, None)
            if callable(fn):
                result[fn_name] = fn
    return result


def build_mcp_server(settings: Any, methods: Mapping[str, Callable[..., Any]], *, role: str | None = None) -> Any:
    """Create a FastMCP server exposing business methods AND built-in tools.

    Business ``methods`` come from registered @api_method functions; built-in
    tools come from the vendored wesktop ``mcp_tools`` modules. Both are
    filtered by the role's tool allow-list (wesktop ROLES registry):
    ``everything`` (deployer) sees all, others see only their allow-listed tools.
    Tools are built via ``Tool.from_function`` so each keeps its real typed
    signature (FastMCP 4.x rejects ``**kwargs``-only wrappers).
    """
    try:
        from fastmcp import FastMCP
        from fastmcp.tools import Tool
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("FastMCP 未安装；本框架尚未发布 PyPI，请从源码安装：pip install -e \".[mcp]\"") from exc

    server = FastMCP(settings.project.name)
    active = resolve_role(role)

    # Built-in tools (vendored from wesktop) + business @api_method methods.
    all_tools = dict(_builtin_tools())
    all_tools.update(methods)

    for tool_name, fn in all_tools.items():
        allowed = active.level == "everything" or active.allows(tool_name) or active.allows(_tool_name(tool_name))
        if not allowed:
            continue
        tool = Tool.from_function(
            fn,
            name=_tool_name(tool_name),
            description=fn.__doc__ or f"FastHTML-Desktop tool: {tool_name}",
        )
        server.add_tool(tool)

    return server
