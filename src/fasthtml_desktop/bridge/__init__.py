# [vendored from kuailexiaozixin/PPX (AGPL-3.0)]
# Adapted: package renamed ppx_py -> fasthtml_desktop; attribution preserved.
# Source: https://github.com/kuailexiaozixin/PPX
# 
"""A small, stable Python/JavaScript RPC boundary."""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from types import MappingProxyType
from typing import Any, Optional

LOGGER = logging.getLogger(__name__)


class BridgeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def api_method(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Explicitly expose a user method under a stable RPC name."""
    if not name or "." not in name:
        raise ValueError("FastHTML-Desktop API 名称必须包含命名空间，例如 user.greet")

    def decorate(function: Callable[..., Any]) -> Callable[..., Any]:
        setattr(function, "__forge_api_method__", name)
        return function

    return decorate


class Bridge:
    """The only object exposed to ``window.pywebview.api``."""

    def __init__(self) -> None:
        self._methods: dict[str, Callable[..., Any]] = {}
        self._window: Any = None
        # 0.2.49: multi-window routing. `None` disables the registry path and
        # keeps the historical single-window behaviour (a Bridge used standalone,
        # or by a test, emits to `_window` exactly as before).
        self._window_registry: Any = None
        # 0.2.52: per-window capability gating. `None` means the global
        # (constructor/`[capabilities]`) gate is the only gate — every
        # pre-0.2.52 behaviour.
        self._capability_registry: Any = None

    @property
    def methods(self) -> Mapping[str, Callable[..., Any]]:
        """Read-only view of registered RPC handlers (public integration point)."""
        return MappingProxyType(self._methods)

    def readiness(self) -> dict[str, Any]:
        """The Python-side bridge readiness payload (0.2.141).

        ``forge.ready()`` currently waits for the ``pywebviewready`` DOM event,
        which only means the js_api object exists. This payload is the forward
        signal that the bridge behind it is assembled: stored method count etc.
        """
        return {"ready": True, "methods": len(self._methods)}

    def set_window(self, window: Any) -> None:
        self._window = window

    def set_window_registry(self, registry: Any) -> None:
        """Install the multi-window registry (0.2.49, G04).

        Without this the bridge stays single-window: ``emit`` targets
        ``_window``, preserving every pre-0.2.49 behaviour. With it, ``emit``
        resolves labels through the registry and ``None`` means the primary.
        """
        self._window_registry = registry

    def set_capability_registry(self, registry: Any) -> None:
        """Install the per-window capability registry (0.2.52).

        Without it, capability gating is exactly the 0.2.41/0.2.44 global set —
        every pre-0.2.52 behaviour. With it, ``call`` consults the effective
        set for the call's target window and answers ``METHOD_NOT_FOUND``
        for a method that window is not granted.
        """
        self._capability_registry = registry

    def register(self, name: str, handler: Callable[..., Any]) -> None:
        if name in self._methods:
            raise ValueError(f"FastHTML-Desktop API 已注册: {name}")
        self._methods[name] = handler

    def register_api(self, api: object) -> None:
        # 0.2.34: a class whose __init__ needs arguments used to raise a raw
        # `TypeError: Api.__init__() missing 1 required positional argument` —
        # technically correct but useless, because the fix is to pass an INSTANCE
        # (already constructed with its arguments), not the class. Wrap it.
        if isinstance(api, type):
            try:
                target: object = api()
            except TypeError as exc:
                raise ValueError(
                    f"业务 API 类 {api.__name__} 的 __init__ 需要参数（{exc}）；"
                    "请先构造实例再传入：register_api(Api(config))"
                ) from exc
        else:
            target = api

        found = 0
        nested: list[str] = []
        for _, member in inspect.getmembers(target, predicate=callable):
            name = getattr(member, "__forge_api_method__", None)
            if name:
                self.register(name, member)
                found += 1
            elif isinstance(member, type):
                # A nested class (e.g. `class Api:` in a module) whose methods
                # carry the marker — collect names for an actionable error.
                for _, nested_member in inspect.getmembers(member, predicate=callable):
                    nested_name = getattr(nested_member, "__forge_api_method__", None)
                    if nested_name:
                        nested.append(nested_name)
        if not found:
            if nested:
                raise ValueError(
                    "业务 API 的 @api_method 定义在类 "
                    f"{', '.join(nested)} 中；请把这些方法改为模块级函数，"
                    "或直接向 register_api() 传入类的实例/类对象。"
                )
            raise ValueError("业务 API 没有使用 @api_method 注册任何方法")

    def call(self, method: str, params: Any = None, request_id: Optional[str] = None,
             window: Optional[str] = None) -> dict[str, Any]:
        """Invoke a registered RPC and return the JSON envelope.

        0.2.52: ``window`` names the calling window's label; the per-window
        capability registry decides whether *method* is granted for it and
        answers ``METHOD_NOT_FOUND`` when not (the 0.2.41 contract). ``None``
        (the default) is the single-window case: the global gate only, exactly
        as before.
        """
        request_id = request_id or uuid.uuid4().hex
        try:
            # 0.2.52: per-window gate first — a method this window is not
            # granted must be indistinguishable from an unregistered one.
            if self._capability_registry is not None and window:
                if not self._capability_registry.allows(method, window):
                    raise BridgeError(
                        "METHOD_NOT_FOUND",
                        f"窗口 {window!r} 未被授予 API: {method}",
                    )
            handler = self._methods.get(method)
            if handler is None:
                raise BridgeError("METHOD_NOT_FOUND", f"未注册的 API: {method}")
            if params is None:
                arguments, keywords = (), {}
            elif isinstance(params, Mapping):
                arguments, keywords = (), dict(params)
            elif isinstance(params, Sequence) and not isinstance(params, (str, bytes, bytearray)):
                arguments, keywords = tuple(params), {}
            else:
                raise BridgeError("INVALID_PARAMS", "params 必须是对象、数组或 null")
            try:
                inspect.signature(handler).bind(*arguments, **keywords)
            except TypeError as exc:
                raise BridgeError("INVALID_PARAMS", str(exc)) from exc
            data = _resolve_awaitable(handler(*arguments, **keywords))
            try:
                json.dumps(data, allow_nan=False)
            except (TypeError, ValueError) as exc:
                raise BridgeError(
                    "INVALID_RESULT", "Python API 返回值必须是可序列化的 JSON 数据"
                ) from exc
            return {"ok": True, "data": data, "error": None, "requestId": request_id}
        except BridgeError as exc:
            return self._failure(exc.code, str(exc), request_id)
        except Exception:
            LOGGER.exception("FastHTML-Desktop Python API 执行失败: method=%s requestId=%s", method, request_id)
            return self._failure("INTERNAL_ERROR", "Python API 执行失败", request_id)

    def emit(self, event: str, data: Any, *, window: str | None = None) -> None:
        """Deliver a server-side event to the page's ``__forgeDispatch`` listener.

        0.2.49: ``window`` names a specific window label (see
        :class:`fasthtml_desktop.windows.WindowRegistry`); ``None`` (the
        default) resolves to the primary window, which is the historical
        single-window behaviour.

        Fire-and-forget: returns ``None`` and never raises. Two failure modes
        used to escape to the caller before 0.2.14:

        1. ``json.dumps(data, allow_nan=False)`` raises ``TypeError`` /
           ``ValueError`` when *data* is not JSON-serializable or carries a
           NaN/Infinity. ``Bridge.call`` catches the same pair and answers
           ``INVALID_RESULT``; ``emit`` has no such channel, so the exception
           propagated into whatever thread called emit — a progress callback
           inside a download, or a business handler mid-RPC (surfacing as an
           opaque ``INTERNAL_ERROR``).
        2. ``window.evaluate_js`` raises when the window is tearing down
           (pywebview closes asynchronously), which used to crash the emitter
           for an event that simply had nowhere to land.

        Both are now logged and dropped: an event that cannot be delivered
        must not kill the emitter.

        0.2.49: ``window`` names a specific window label (0.2.43's registry);
        ``None`` keeps resolving to the primary, which is the historical
        behaviour every existing caller relies on.
        """
        target = self._window_registry.resolve(window) if self._window_registry else self._window
        if target is None:
            return
        try:
            event_json = json.dumps(event)
            data_json = json.dumps(data, allow_nan=False)
            target.evaluate_js(
                f"if (typeof window.__forgeDispatch === 'function') window.__forgeDispatch({event_json}, {data_json})"
            )
        except (TypeError, ValueError) as exc:
            LOGGER.warning("FastHTML-Desktop 事件负载不可序列化，已丢弃: event=%s err=%s", event, exc)
        except Exception:
            LOGGER.warning("FastHTML-Desktop 事件投递失败，已丢弃: event=%s", event, exc_info=True)

    @staticmethod
    def _failure(code: str, message: str, request_id: str) -> dict[str, Any]:
        return {
            "ok": False,
            "data": None,
            "error": {"code": code, "message": message},
            "requestId": request_id,
        }


def _resolve_awaitable(value: Any) -> Any:
    """Resolve async business methods behind pywebview's synchronous JS API."""
    if not inspect.isawaitable(value):
        return value
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(value)

    result: list[Any] = []
    failure: list[BaseException] = []

    def run() -> None:
        try:
            result.append(asyncio.run(value))
        except BaseException as exc:
            failure.append(exc)

    worker = threading.Thread(target=run, name="forge-async-api", daemon=True)
    worker.start()
    worker.join()
    if failure:
        raise failure[0]
    return result[0]


class JavascriptAPI:
    """Only expose RPC dispatch; registration and event emission stay in Python."""

    def __init__(self, bridge: Bridge) -> None:
        self._bridge = bridge

    def call(self, method: str, params: Any = None, request_id: Optional[str] = None) -> dict[str, Any]:
        return self._bridge.call(method, params, request_id)

    def ready(self) -> dict[str, Any]:
        """The Python-side bridge readiness signal (0.2.141).

        The DOM ``pywebviewready`` event only proves the js_api object exists;
        this reports whether the bridge behind it is assembled.
        """
        return self._bridge.readiness()
