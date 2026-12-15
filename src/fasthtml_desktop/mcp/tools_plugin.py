"""MCP tool plugins (0.2.65 — "any functionality is plugin-ized", fifth station).

Before 0.2.65 the agent-facing tool surface was a hand-maintained table
(``_BUILTIN_MODULES`` + ``_BUILTIN_TOOL_NAMES``) inside ``mcp/server.py``: adding
or removing a tool meant editing a dict literal in the server module, and a
plugin object could not contribute agent-facing tools at all.

This module turns each tool module into an ordinary plugin:

* ``McpToolPlugin`` — a :class:`Plugin` whose ``tools()`` mapping is what the
  MCP server exposes (keys are the agent-visible tool names);
* the six vendored tool modules (filesystem/git/ask_user/deployment/review/
  testing) become six first-party tool plugins;
* :func:`register_mcp_tool_plugin` registers third-party tool plugins through
  the same validation as the other registries (0.2.32: non-empty name,
  callable tools, NO duplicate names — a squatted built-in module name is
  refused outright);
* :func:`collect_mcp_tools` is the single collection point ``build_mcp_server``
  uses, so the role filter keeps working unchanged.

A tool plugin may ALSO expose RPC ``commands()`` (composition: one object,
two surfaces) — the plugin protocol never forced a choice.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping

from ..plugin import Plugin, validate_plugin


class McpToolPlugin(Plugin):
    """A plugin that contributes agent-facing MCP tools.

    ``tools()`` returns ``{tool_name: callable}``; the callables are the ones
    FastMCP exposes by name (sanitised by ``mcp.server._tool_name``).
    """

    def tools(self) -> Mapping[str, Callable[..., Any]]:
        return {}


# ---------------------------------------------------------------------------
# The six first-party tool plugins (vendored from wesktop's mcp_tools)
# ---------------------------------------------------------------------------

class FilesystemToolsPlugin(McpToolPlugin):
    name = "filesystem"

    def tools(self):
        from ..mcp_tools.filesystem import edit_file, list_files, read_file, search_files, write_file
        return {
            "read_file": read_file, "write_file": write_file, "edit_file": edit_file,
            "list_files": list_files, "search_files": search_files,
        }


class GitToolsPlugin(McpToolPlugin):
    name = "git"

    def tools(self):
        from ..mcp_tools.git import git_commit, git_diff, git_log, git_status
        return {
            "git_status": git_status, "git_diff": git_diff,
            "git_commit": git_commit, "git_log": git_log,
        }


class AskUserToolsPlugin(McpToolPlugin):
    name = "ask_user"

    def tools(self):
        from ..mcp_tools.ask_user import ask_user
        return {"ask_user": ask_user}


class DeploymentToolsPlugin(McpToolPlugin):
    name = "deployment"

    def tools(self):
        from ..mcp_tools.deployment import check_pipeline, create_prod_pr, stage_branch
        return {
            "stage_branch": stage_branch, "create_prod_pr": create_prod_pr,
            "check_pipeline": check_pipeline,
        }


class ReviewToolsPlugin(McpToolPlugin):
    name = "review"

    def tools(self):
        from ..mcp_tools.review import post_review_comment
        return {"post_review_comment": post_review_comment}


class TestingToolsPlugin(McpToolPlugin):
    name = "testing"

    def tools(self):
        from ..mcp_tools.testing import run_tests
        return {"run_tests": run_tests}


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_BUILTIN_TOOL_PLUGINS: tuple[McpToolPlugin, ...] = (
    FilesystemToolsPlugin(), GitToolsPlugin(), AskUserToolsPlugin(),
    DeploymentToolsPlugin(), ReviewToolsPlugin(), TestingToolsPlugin(),
)
_BUILTIN_NAMES: frozenset[str] = frozenset(p.name for p in _BUILTIN_TOOL_PLUGINS)
# 0.2.154: the flat set of built-in TOOL names (read_file, git_status, …).
# A tool plugin squatting one of these at registration time is refused at the
# door — 0.2.148 already refused the collision at collection time; the
# registry layer must not let the squatting through first.
# server.py imports tools_plugin only lazily (inside its functions), so a
# module-level import back from tools_plugin is cycle-free and keeps this set
# authoritative without duplicating server._BUILTIN_TOOL_NAMES by hand.
from .server import _BUILTIN_TOOL_NAMES as _BUILTIN_TOOL_NAMES_FOR_REFUSAL
_BUILTIN_TOOL_NAMES_FLAT: frozenset[str] = frozenset(
    n for names in _BUILTIN_TOOL_NAMES_FOR_REFUSAL.values() for n in names
)

_TOOL_PLUGINS: list[McpToolPlugin] = []


def register_mcp_tool_plugin(plugin: Any) -> None:
    """Register a third-party MCP tool plugin (0.2.32 discipline).

    The plugin is validated by the plugin protocol (``validate_plugin``) plus
    its own surface (:meth:`tools` must return a mapping of callables). A name
    colliding with a built-in tool module is refused — squatting `filesystem`
    must not silently replace the file tools.
    """
    namespace = validate_plugin(plugin)
    tools = plugin.tools()
    if not isinstance(tools, Mapping):
        raise ValueError(
            f"MCP 工具插件 {namespace!r} 的 tools() 必须返回 {{名称: 可调用对象}} 映射"
        )
    for tool_name, handler in tools.items():
        if not isinstance(tool_name, str) or not tool_name.strip():
            raise ValueError(f"MCP 工具插件 {namespace!r} 含空工具名: {tool_name!r}")
        if not callable(handler):
            raise ValueError(
                f"MCP 工具插件 {namespace!r} 的工具 {tool_name!r} 不是可调用对象"
            )
    # 0.2.154: refuse tool-name squatting of a built-in at the door. 0.2.148
    # refuses the same squatting at collection time; a globally-registered
    # plugin must be refused at registration time, naming both sides, so the
    # failure is early and actionable instead of deep in server construction.
    for tool_name in tools:
        if tool_name in _BUILTIN_TOOL_NAMES_FLAT:
            raise ValueError(
                f"MCP 工具插件 {namespace!r} 的工具名 {tool_name!r} 已被内建工具占用"
                f"（蹲占内建工具名会静默顶替，已拒绝）"
            )
    if namespace in _BUILTIN_NAMES:
        raise ValueError(
            f"MCP 工具模块名 {namespace!r} 已被内建插件占用（蹲占内建模块名，已拒绝）"
        )
    if any(p.name == namespace for p in _TOOL_PLUGINS):
        raise ValueError(
            f"MCP 工具插件已注册: {namespace}（重复注册会覆盖上一个，已拒绝）"
        )
    _TOOL_PLUGINS.append(plugin)


def iter_mcp_tool_plugins(plugins: Any = None) -> list[McpToolPlugin]:
    """The tool plugins to expose: explicit list, else builtins + registered."""
    if plugins is not None:
        return list(plugins)
    return list(_BUILTIN_TOOL_PLUGINS) + list(_TOOL_PLUGINS)


def collect_mcp_tools(plugins: Any = None) -> dict[str, Callable[..., Any]]:
    """The flat ``{tool_name: callable}`` map for the MCP server.

    Collisions are REFUSED by name (0.2.148): two plugins exposing the same
    tool name would otherwise silently shadow each other (later wins) — a
    third-party plugin could quietly replace the built-in ``read_file``.
    An explicit ``plugins=[...]`` list that replaces a whole module still
    works, because it replaces at the module level, not the tool level.
    """
    collected: dict[str, Callable[..., Any]] = {}
    owners: dict[str, str] = {}
    for plugin in iter_mcp_tool_plugins(plugins):
        namespace = getattr(plugin, "name", type(plugin).__name__)
        for tool_name, handler in plugin.tools().items():
            if tool_name in owners:
                raise ValueError(
                    f"MCP 工具名冲突: {tool_name!r} 同时由插件 "
                    f"{owners[tool_name]!r} 与 {namespace!r} 提供"
                    "（静默覆盖会顶掉内建工具，已拒绝）"
                )
            owners[tool_name] = namespace
            collected[tool_name] = handler
    return collected