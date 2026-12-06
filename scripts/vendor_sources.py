"""One-off vendoring script: writes the PPX/wesktop source we read via raw into
the FastHTML-Desktop tree. Kept in scripts/ for provenance; each file gets an upstream
attribution header. The code bodies are the upstream code verbatim except for
the package rename ppx_py -> fasthtml_desktop.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "fasthtml_desktop"

PPX = "kuailexiaozixin/PPX (AGPL-3.0)"
WES = "kuailexiaozixin/wesktop (MIT)"

HEADER_PPX = f'"""[vendored from {PPX}]\nAdapted: package renamed ppx_py -> fasthtml_desktop; attribution preserved.\nSource: https://github.com/kuailexiaozixin/PPX\n"""\n\n'
HEADER_WES = f'"""[vendored from {WES}]\nAdapted for FastHTML-Desktop; MIT notice preserved.\nSource: https://github.com/kuailexiaozixin/wesktop\n"""\n\n'


def write(rel: str, header: str, body: str) -> None:
    p = PKG / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    body = body.replace("ppx_py", "fasthtml_desktop").replace("PPX", "FastHTML-Desktop").replace("ppx.toml", "forge.toml")
    p.write_text(header + body.lstrip("\n"), encoding="utf-8")
    print("wrote", p.relative_to(ROOT))


# ---------------------------------------------------------------------------
# PPX bridge.py -> fasthtml_desktop/bridge/__init__.py
# ---------------------------------------------------------------------------
write("bridge/__init__.py", HEADER_PPX, r'''
"""A small, stable Python/JavaScript RPC boundary."""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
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

    def set_window(self, window: Any) -> None:
        self._window = window

    def register(self, name: str, handler: Callable[..., Any]) -> None:
        if name in self._methods:
            raise ValueError(f"FastHTML-Desktop API 已注册: {name}")
        self._methods[name] = handler

    def register_api(self, api: object) -> None:
        found = 0
        for _, member in inspect.getmembers(api, predicate=callable):
            name = getattr(member, "__forge_api_method__", None)
            if name:
                self.register(name, member)
                found += 1
        if not found:
            raise ValueError("业务 API 没有使用 @api_method 注册任何方法")

    def call(self, method: str, params: Any = None, request_id: Optional[str] = None) -> dict[str, Any]:
        request_id = request_id or uuid.uuid4().hex
        try:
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

    def emit(self, event: str, data: Any) -> None:
        if self._window is None:
            return
        event_json = json.dumps(event)
        data_json = json.dumps(data, allow_nan=False)
        self._window.evaluate_js(
            f"if (typeof window.__forgeDispatch === 'function') window.__forgeDispatch({event_json}, {data_json})"
        )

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
''')

# ---------------------------------------------------------------------------
# PPX instance.py -> fasthtml_desktop/instance.py
# ---------------------------------------------------------------------------
write("instance.py", HEADER_PPX, r'''
"""Cross-platform single-instance lock for desktop applications."""

from __future__ import annotations

import errno
import os
from pathlib import Path
from typing import BinaryIO, Optional


class InstanceAlreadyRunning(RuntimeError):
    """Raised when another process owns the application's instance lock."""


class InstanceLock:
    """Hold an OS lock; process exit releases it even after a crash."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._stream: Optional[BinaryIO] = None

    def acquire(self) -> None:
        if self._stream is not None:
            raise InstanceAlreadyRunning("应用已经在运行")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        stream = os.fdopen(descriptor, "r+b")
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            stream.close()
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise InstanceAlreadyRunning("应用已经在运行") from exc
            raise
        try:
            stream.write(f"{os.getpid()}\n".encode("ascii"))
            stream.truncate()
            stream.flush()
        except BaseException:
            stream.close()
            raise
        self._stream = stream

    def release(self) -> None:
        if self._stream is None:
            return
        stream, self._stream = self._stream, None
        stream.close()

    def __enter__(self) -> "InstanceLock":
        self.acquire()
        return self

    def __exit__(self, *_args: object) -> None:
        self.release()
''')

print("vendoring pass 1 done")
