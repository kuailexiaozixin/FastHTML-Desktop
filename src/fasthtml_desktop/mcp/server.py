"""FastMCP server exposure for FastHTML-Desktop applications.

[composed from fastmcp skill + wesktop mcp.py roles] Expose registered
@api_method methods as MCP tools, filtered by the wesktop-derived role registry.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from .roles import role as resolve_role


def _tool_name(rpc_name: str) -> str:
    return re.sub(r"[^0-9A-Za-z_]", "_", rpc_name)


def build_mcp_server(settings: Any, methods: dict[str, Callable[..., Any]], *, role: str | None = None) -> Any:
    """Create a FastMCP server with the role-allowed subset of *methods*.

    Tools are built via ``Tool.from_function`` so each tool keeps the real
    callable's typed signature (FastMCP 4.x rejects ``**kwargs``-only wrappers).
    """
    try:
        from fastmcp import FastMCP
        from fastmcp.tools import Tool
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("FastMCP 未安装；本框架尚未发布 PyPI，请从源码安装：pip install -e \".[mcp]\"") from exc

    server = FastMCP(settings.project.name)
    active = resolve_role(role)

    for rpc_name, fn in methods.items():
        if not active.allows(rpc_name):
            continue
        tool = Tool.from_function(
            fn,
            name=_tool_name(rpc_name),
            description=fn.__doc__ or f"FastHTML-Desktop tool: {rpc_name}",
        )
        server.add_tool(tool)

    return server
