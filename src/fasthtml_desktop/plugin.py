"""Plugin extension point — Tauri's plugin system, in Python.

**Why this module exists (architecture, 0.2.43).**

Tauri's architecture *is* its plugin system: the core crate knows nothing about
tray icons, SQL or updaters. Each `tauri-plugin-*` crate contributes

  * IPC **commands** (a namespaced command surface),
  * **permissions** (the capability layer grants `plugin:command`),
  * **lifecycle hooks** (setup / on_event / run_main_thread),
  * JS bindings shipped alongside.

Before 0.2.43 FastHTML-Desktop had no equivalent: every capability was a literal
entry in `Application._register_core_api`'s dict, so
  * adding one meant editing the framework (no third party could extend it),
  * the capability gate (0.2.41) could only ever describe *built-in* groups,
  * lifecycle work was hardcoded to a single `_on_shown` callback.

`Application(plugins=[...])` turns those into data: each plugin declares its own
namespace, commands and hooks, and becomes a capability group automatically.

Design notes
------------
* A plugin's **name is its namespace**: commands register as
  ``f"{plugin.name}.{command}"`` — the same shape as Tauri's ``plugin:command``.
  Because the gate (0.2.41) keys on the dotted prefix, a plugin is therefore
  gated for free, with no extra wiring.
* Names are validated to ``[a-z][a-z0-9_-]*`` (lowercase, no dot). A dot would
  break the namespace split; uppercase would make the gate case-sensitive in a
  surprising way.
* Command names are **bare** (no dot): the plugin owns everything under its own
  prefix, and a dotted name would silently escape it.
* Nothing here touches the filesystem, the window or the network — plugins do
  that through the `app` they receive.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Mapping

# 0.2.43: a plugin name becomes the RPC prefix, the capability group AND the
# event routing key. It starts with a lowercase letter and contains
# lowercase/uppercase letters, digits, underscore and hyphen.
#
# 0.2.61 widened the "second char onwards" rule to allow UPPERCASE: the core
# plugin ``ApplicationUpdatePlugin`` registers under the camelCase group
# ``applicationUpdate`` (a public RPC surface since 0.2.41 — renaming it would
# break every app), so a strict lowercase slug rule would refuse the
# framework's own plugin. The FIRST letter stays lowercase: that keeps names
# unambiguous as "namespace prefix" and rejects the accidental ``Tray``.
_PLUGIN_NAME_RE = re.compile(r"[a-z][a-zA-Z0-9_-]*\Z")
_MAX_NAME = 64


class Plugin:
    """Base class for a framework plugin.

    Subclass it and override what you need::

        class TrayPlugin(Plugin):
            name = "tray"

            def setup(self, app):
                self.app = app

            def commands(self):
                return {"toggle": self.toggle}

            def on_event(self, event, *args):
                if event == "closing":
                    self.remember_visibility()

    ``Application(plugins=[TrayPlugin()])`` then registers
    ``tray.toggle`` and forwards lifecycle events to ``on_event``.
    """

    #: Lowercase slug; becomes the RPC namespace AND the capability group.
    name: str = ""

    def setup(self, app: Any) -> None:
        """Called once, at Application construction, before any command runs.

        Register business API methods with ``app.register_api(...)``, keep the
        ``app`` reference, or do nothing.
        """

    def commands(self) -> Mapping[str, Callable[..., Any]]:
        """Return ``{bare_name: handler}`` to expose as ``<name>.<bare_name>``."""
        return {}

    def on_event(self, event: str, *args: Any) -> None:
        """Receive lifecycle events: ``startup``, ``shown``, ``closing``.

        Must not raise into the GUI event loop for ``shown``/``closing`` — the
        caller guards those, but a plugin that needs to fail loudly should do so
        in ``setup`` instead.
        """

    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return f"<{type(self).__name__} name={self.name!r}>"


class SduiProviderPlugin(Plugin):
    """A plugin that supplies an SDUI screen (0.2.64).

    An SDUI provider is an async callable returning ``(ui_tree, initial_state)``
    — the contract ``register_sdui_provider`` has always enforced (0.2.32).
    This subclass lets a provider be an ordinary plugin, so ONE object can
    contribute both surfaces at once:

        class Dashboard(SduiProviderPlugin):
            name = "dashboard"

            async def provide(self):
                return {"type": "column", "props": {"children": []}}, {"count": 0}

            def commands(self):
                return {"refresh": self.refresh}

        app = Application(settings, plugins=[Dashboard()])
        register_sdui_provider("dashboard", Dashboard())   # or via the app

    Registering through ``register_sdui_provider`` validates the plugin like any
    other (``validate_plugin``), requires ``provide`` to be async, and REFUSES a
    ``name`` that disagrees with the plugin's declared namespace — a plugin
    cannot silently register under a name it does not own.
    """

    async def provide(self) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return ``(ui_tree, initial_state)`` for this provider's screen."""
        raise NotImplementedError(
            f"{type(self).__name__} 必须实现 provide()（async，返回 (ui_tree, initial_state)）"
        )


def validate_plugin(plugin: Any) -> str:
    """Validate one plugin and return its namespace.

    Raises ``ValueError`` with an actionable message — a bad plugin is a
    programming error that should surface at construction, not at first call
    (the 0.2.32 lesson from the SDUI registry).
    """
    name = getattr(plugin, "name", None)
    if not isinstance(name, str) or not name:
        raise ValueError(
            f"插件 {type(plugin).__name__} 必须声明非空的 name 属性"
            f"（它会成为 RPC 命名空间与能力组名）"
        )
    if len(name) > _MAX_NAME:
        raise ValueError(f"插件名过长（最多 {_MAX_NAME} 字符）: {name!r}")
    if not _PLUGIN_NAME_RE.match(name):
        raise ValueError(
            f"插件名必须是小写 slug（字母开头，仅含 a-z 0-9 _ -，不含点）: {name!r}"
        )
    for attribute in ("setup", "commands", "on_event"):
        if not callable(getattr(plugin, attribute, None)):
            raise ValueError(
                f"插件 {name!r} 缺少可调用的 {attribute}()；请继承 Plugin 基类"
            )
    return name


def collect_commands(plugin: Any) -> dict[str, Callable[..., Any]]:
    """Return the plugin's commands as fully-qualified ``namespace.name`` keys.

    A bare (dotted) command name is rejected: the plugin owns exactly one
    namespace, and letting a name contain a dot would let it register into
    *another* plugin's (or a core) namespace and slip past the capability gate.
    """
    namespace = validate_plugin(plugin)
    raw = plugin.commands()
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise ValueError(
            f"插件 {namespace!r} 的 commands() 必须返回 {{名称: 可调用对象}} 映射"
            f"，得到 {type(raw).__name__}"
        )
    out: dict[str, Callable[..., Any]] = {}
    for command, handler in raw.items():
        if not isinstance(command, str) or not command or "." in command:
            raise ValueError(
                f"插件 {namespace!r} 的命令名必须是非空、不含点的字符串: {command!r}"
                f"（命名空间由插件名提供）"
            )
        if not callable(handler):
            raise ValueError(f"插件 {namespace!r} 的命令 {command!r} 不是可调用对象")
        out[f"{namespace}.{command}"] = handler
    return out