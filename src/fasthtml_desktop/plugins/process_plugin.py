"""Twelfth official plugin: scoped subprocesses (``process`` namespace).

Before 0.2.79 the app's JavaScript had no way to run a child process — Tauri
ships ``process``/``shell`` plugins for exactly this, and an app needing to
drive a helper binary (git, ffmpeg, a bundled tool) had to hand-roll a
business ``@api_method`` per tool.

A subprocess capability is the most dangerous surface a framework can expose,
so this plugin follows Tauri's own model — an **explicit command allowlist**:

    ProcessPlugin(commands=["git", "ffmpeg"])   # the app declares its tools
    process.run   {command, args?, cwd?, env?, timeoutS?}
        -> {"code", "stdout", "stderr"}
    process.spawn {command, args?, cwd?, env?, stdin?}  -> {"id", "pid"}
    process.poll  {id}                          -> {"running", "exitCode"[, "stdout","stderr"]}
    process.kill  {id}                          -> {"killed": bool}
    process.writeStdin {id, data}             -> {"written": n}     (0.2.84)
    process.closeStdin {id}                   -> {"closed": bool}
    process.capability                        -> {"available", "commands"}

Spawned children stream live (0.2.81): ``process.stdout`` / ``process.stderr``
events carry ``{id, line}`` per line, ``process.exit`` carries
``{id, exitCode}``; the last 200 lines per stream are kept as a tail that
``poll`` returns once the child has exited.

Safety properties (each pinned by a test):

* **deny-by-default allowlist** — with no commands declared, EVERY run/spawn
  is refused; a command not on the list is refused BEFORE any process is
  created (the runner is never called), and allowlist entries themselves
  must be bare names (no path separators — no smuggling ``/bin/sh`` past
  the list);
* **no shell** — processes run as argv vectors (``subprocess`` without
  ``shell=True``), so metacharacters in arguments are data, never syntax;
* **cwd confinement** — an explicit ``cwd`` must resolve inside the app data
  dir (the fs plugin's default root); the default cwd IS the data dir;
* **timeouts** — ``run`` is bounded (default 10 s, max 30 s) and a timeout is
  ``PROCESS_TIMEOUT``, not a hung renderer thread;
* **children are reaped** — ``closing`` kills every spawned child (no
  orphans outliving the app).

The runner/spawner are injectable, so tests never spawn a real process.
"""
from __future__ import annotations

import logging
import os
import shutil
import signal
import subprocess
import threading
from collections import deque
from pathlib import Path
from typing import Any, Callable, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin

LOGGER = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_S = 10.0
_MAX_TIMEOUT_S = 30.0

# 0.2.147: process.run's stdout/stderr are capped per stream. A command that
# prints a lot (git log on a huge repo) must not put an unbounded string into
# ONE JSON-RPC response; the cap marks the truncation honestly.
_RUN_CAP_BYTES = 64 * 1024
_RUN_CAP_MARKER = "...[输出已截断：超过 {n} 字节上限，仅保留首段]"


def _cap_stream(text: str, cap: int) -> str:
    if len(text.encode("utf-8", "surrogateescape")) <= cap:
        return text
    return text[:cap] + _RUN_CAP_MARKER.format(n=cap)
# 0.2.137: a child exiting does NOT mean its pipes are drained. These bounds are
# for "exited but not drained": the exit event waits for the reader threads to
# reach EOF (bounded, because a grandchild can inherit the pipe and hold it
# open), and poll reports a draining state instead of reaping and losing lines.
_STREAM_DRAIN_TIMEOUT_S = 5.0
_POLL_DRAIN_TIMEOUT_S = 1.0


def _default_runner(argv, cwd, env, timeout_s):
    """Run *argv* to completion, capturing output. Returns (code, out, err)."""
    completed = subprocess.run(
        argv, cwd=cwd, env=env, timeout=timeout_s, capture_output=True, check=False)
    return completed.returncode, completed.stdout, completed.stderr


def _default_spawner(argv, cwd, env, stdin_mode="devnull"):
    """Start *argv* with piped streams (read live by the plugin's reader threads).

    ``stdin_mode="pipe"`` wires a writable stdin (see ``writeStdin``);
    anything else leaves stdin as DEVNULL (0.2.79 behaviour, unchanged).

    0.2.138: the child starts in its OWN process group so ``closing`` can
    kill the whole tree (a child that spawns its own children must not leave
    grandchildren running after the app exits). POSIX uses a new session;
    Windows uses CREATE_NEW_PROCESS_GROUP — a flag, not a shell.
    """
    popen_kwargs: dict[str, Any] = {}
    if os.name == "posix":
        popen_kwargs["start_new_session"] = True
    elif os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    return subprocess.Popen(
        argv, cwd=cwd, env=env,
        stdin=subprocess.PIPE if stdin_mode == "pipe" else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, **popen_kwargs)


def _kill_process_group(pid: int) -> bool:
    """Best-effort kill of the whole process group/tree rooted at *pid* (0.2.138).

    POSIX: the child was started with ``start_new_session=True``, so its pgid
    equals its pid and ``killpg`` reaches its descendants. Windows:
    ``taskkill /T /F /PID`` takes the OS process tree. Either way this is
    deliberately best-effort: the caller still kills the direct child, so a
    group-kill failure never leaves the previous behaviour broken.
    """
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    try:
        if os.name == "posix":
            os.killpg(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
            return True
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(pid)],
                capture_output=True, timeout=10, check=False)
            return True
    except Exception:
        return False
    return False


def _kill_handle(handle: Any) -> bool:
    """Kill a spawned child, then its group/tree (0.2.138; keep doubles safe)."""
    killed = False
    killer = getattr(handle, "kill", None)
    if callable(killer):
        try:
            killer()
            killed = True
        except Exception:
            killed = False
    # Group/tree killing is only attempted for REAL Popen handles: a test
    # double or another spawner's object must never reach taskkill/killpg.
    if isinstance(handle, subprocess.Popen):
        _kill_process_group(int(getattr(handle, "pid", 0) or 0))
    return killed


class ProcessPlugin(Plugin):
    """Allowlisted subprocess execution for the UI."""

    name = "process"

    def __init__(
        self,
        commands: list[str] | None = None,
        runner: Callable[..., Any] | None = None,
        spawner: Callable[..., Any] | None = None,
    ) -> None:
        allowlist: list[str] = []
        for entry in commands or []:
            if not isinstance(entry, str) or not entry.strip():
                raise ValueError(f"process commands 必须是 非空字符串条目，得到 {entry!r}")
            name = entry.strip()
            if "/" in name or "\\" in name:
                # A path in the allowlist would smuggle a specific binary past
                # PATH resolution; bare names only (Tauri's stance too).
                raise ValueError(
                    f"process commands 条目必须是裸命令名（不含路径分隔符），得到 {name!r}")
            allowlist.append(name)
        self._allowlist = allowlist
        self._runner = runner or _default_runner
        self._spawner = spawner or _default_spawner
        self._app: Any = None
        self._lock = threading.RLock()
        self._children: dict[int, Any] = {}
        self._next_id = 1

    # --- Plugin protocol --------------------------------------------------------------

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        return {
            "capability": self._capability,
            "run": self._run,
            "spawn": self._spawn,
            "poll": self._poll,
            "kill": self._kill,
            "writeStdin": self._write_stdin,
            "closeStdin": self._close_stdin,
        }

    def on_event(self, event: str, *args: Any) -> None:
        if event == "closing":
            self._kill_all()

    # --- plumbing ------------------------------------------------------------------------

    def _data_dir(self) -> Path:
        settings = getattr(self._app, "settings", None)
        if settings is None:
            raise BridgeError("INTERNAL_ERROR", "process 插件尚未 setup（未挂载到 Application）")
        return Path(settings.app_data_dir).resolve()

    def _resolve_command(self, raw: Any) -> str:
        """Validate + resolve a command name against the allowlist and PATH."""
        if not isinstance(raw, str) or not raw.strip():
            raise BridgeError("INVALID_PARAMS", f"command 必须是非空字符串，得到 {raw!r}")
        name = raw.strip()
        if "/" in name or "\\" in name:
            raise BridgeError(
                "INVALID_PARAMS",
                f"command 必须是裸命令名（不含路径分隔符）；用允许列表中的名字，得到 {name!r}",
            )
        matched = next((c for c in self._allowlist if c.lower() == name.lower()), None)
        if matched is None:
            raise BridgeError(
                "COMMAND_NOT_ALLOWED",
                f"命令不在允许列表内：{name!r}（允许：{self._allowlist!r}；"
                "默认拒绝全部，请在构造 ProcessPlugin(commands=[...]) 时声明）",
            )
        resolved = shutil.which(matched)
        if resolved is None:
            raise BridgeError(
                "COMMAND_NOT_FOUND",
                f"命令 {matched!r} 不在 PATH 中（已通过允许列表，但找不到可执行文件）",
            )
        return resolved

    def _validate_args(self, raw: Any) -> list[str]:
        if raw is None:
            return []
        if not isinstance(raw, (list, tuple)) or any(not isinstance(a, str) for a in raw):
            raise BridgeError("INVALID_PARAMS", f"args 必须是字符串数组，得到 {raw!r}")
        return list(raw)

    def _validate_env(self, raw: Any) -> dict[str, str] | None:
        if raw is None:
            return None
        if not isinstance(raw, Mapping) or any(
                not isinstance(k, str) or not isinstance(v, str) for k, v in raw.items()):
            raise BridgeError("INVALID_PARAMS", f"env 必须是 {{字符串: 字符串}} 映射，得到 {raw!r}")
        return dict(raw)

    def _validate_cwd(self, raw: Any) -> str:
        base = self._data_dir()
        if raw is None:
            resolved = base
        else:
            if not isinstance(raw, str) or not raw.strip():
                raise BridgeError("INVALID_PARAMS", f"cwd 必须是非空字符串，得到 {raw!r}")
            candidate = Path(raw.strip()).expanduser()
            if not candidate.is_absolute():
                candidate = base / candidate
            resolved = candidate.resolve()
            if not resolved.is_relative_to(base):
                raise BridgeError(
                    "INVALID_PARAMS",
                    f"cwd 必须位于应用数据目录内：{raw!r}（解析为 {resolved}）",
                )
        # 0.2.81: the data dir may not exist yet on a fresh install; a
        # nonexistent cwd makes Popen fail with an opaque OS error — create
        # it (same mkdir-parents precedent as the fs plugin's writes).
        resolved.mkdir(parents=True, exist_ok=True)
        return str(resolved)

    def _validate_timeout(self, raw: Any) -> float:
        if raw is None:
            return _DEFAULT_TIMEOUT_S
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise BridgeError("INVALID_PARAMS", f"timeoutS 必须是数字，得到 {raw!r}")
        timeout = float(raw)
        if not (0 < timeout <= _MAX_TIMEOUT_S):
            raise BridgeError(
                "INVALID_PARAMS", f"timeoutS 必须在 (0, {_MAX_TIMEOUT_S:g}] 内，得到 {raw!r}")
        return timeout

    def _kill_all(self) -> None:
        with self._lock:
            entries = list(self._children.values())
            self._children.clear()
        for entry in entries:
            _kill_handle(entry["handle"])

    # --- commands --------------------------------------------------------------------------

    def _capability(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return {"available": True, "commands": list(self._allowlist)}

    def _argv(self, kwargs: Mapping[str, Any], args: tuple) -> tuple[str, list[str]]:
        command = kwargs.get("command", args[0] if args else None)
        resolved = self._resolve_command(command)
        argv_rest = self._validate_args(kwargs.get("args"))
        return resolved, argv_rest

    def _run(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        resolved, argv_rest = self._argv(kwargs, args)
        cwd = self._validate_cwd(kwargs.get("cwd"))
        env = self._validate_env(kwargs.get("env"))
        timeout = self._validate_timeout(kwargs.get("timeoutS", kwargs.get("timeout_s")))
        try:
            code, stdout, stderr = self._runner([resolved, *argv_rest], cwd, env, timeout)
        except subprocess.TimeoutExpired as exc:
            raise BridgeError(
                "PROCESS_TIMEOUT", f"子进程超时（{timeout:g}s）：{resolved} {argv_rest}"
            ) from exc
        except Exception as exc:
            raise BridgeError("PROCESS_FAILED", f"子进程启动失败：{exc}") from exc
        stdout_text = stdout.decode("utf-8", "replace") if isinstance(stdout, (bytes, bytearray)) else str(stdout)
        stderr_text = stderr.decode("utf-8", "replace") if isinstance(stderr, (bytes, bytearray)) else str(stderr)
        return {
            "code": int(code),
            "stdout": _cap_stream(stdout_text, _RUN_CAP_BYTES),
            "stderr": _cap_stream(stderr_text, _RUN_CAP_BYTES),
        }

    def _spawn(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        resolved, argv_rest = self._argv(kwargs, args)
        cwd = self._validate_cwd(kwargs.get("cwd"))
        env = self._validate_env(kwargs.get("env"))
        # 0.2.84: opt-in stdin pipe. Absent/"devnull" keeps 0.2.79 behaviour
        # (stdin discarded); "pipe" wires a writable stdin for writeStdin.
        stdin_mode = kwargs.get("stdin", "devnull")
        if stdin_mode not in ("pipe", "devnull"):
            raise BridgeError(
                "INVALID_PARAMS", f"stdin 必须是 'pipe' 或 'devnull'，得到 {stdin_mode!r}")
        try:
            handle = self._spawner([resolved, *argv_rest], cwd, env, stdin_mode)
        except Exception as exc:
            raise BridgeError("PROCESS_FAILED", f"子进程启动失败：{exc}") from exc
        entry: dict[str, Any] = {
            "handle": handle,
            "stdout": deque(maxlen=200),
            "stderr": deque(maxlen=200),
            "stdin": getattr(handle, "stdin", None),
            "open_streams": sum(
                1 for name in ("stdout", "stderr") if getattr(handle, name, None) is not None),
            "pump_done": threading.Event(),
        }
        if entry["open_streams"] == 0:
            entry["pump_done"].set()
        with self._lock:
            child_id = self._next_id
            self._next_id += 1
            self._children[child_id] = entry
        # 0.2.81: stream the child's output live (daemon threads; never raise
        # into them). Handles without real streams (test doubles) simply get
        # no threads — poll/kill behave exactly as before.
        self._start_stream_threads(child_id, entry)
        return {"id": child_id, "pid": int(getattr(handle, "pid", 0) or 0)}

    def _start_stream_threads(self, child_id: int, entry: dict[str, Any]) -> None:
        handle = entry["handle"]
        for stream_name in ("stdout", "stderr"):
            stream = getattr(handle, stream_name, None)
            if stream is None:
                continue
            threading.Thread(
                target=self._pump_lines, args=(child_id, entry, stream_name, stream),
                daemon=True, name=f"fasthtml-proc-{child_id}-{stream_name}",
            ).start()
        if callable(getattr(handle, "wait", None)):
            threading.Thread(
                target=self._watch_exit, args=(child_id, entry),
                daemon=True, name=f"fasthtml-proc-{child_id}-exit",
            ).start()

    def _pump_lines(self, child_id: int, entry: dict[str, Any],
                    stream_name: str, stream: Any) -> None:
        tail: deque = entry[stream_name]
        event = f"process.{stream_name}"
        try:
            for raw in iter(stream.readline, b""):
                text = raw.decode("utf-8", "replace").rstrip("\r\n") \
                    if isinstance(raw, (bytes, bytearray)) else str(raw).rstrip("\r\n")
                tail.append(text)
                self._fire(event, {"id": child_id, "line": text})
        except Exception:
            pass    # a broken pipe/stream must never kill the reader silently-wrong
        finally:
            self._mark_pump_done(entry)

    def _mark_pump_done(self, entry: dict[str, Any]) -> None:
        """Record that one reader stream reached EOF (0.2.137)."""
        with self._lock:
            entry["open_streams"] = entry.get("open_streams", 0) - 1
            if entry["open_streams"] <= 0:
                entry.setdefault("pump_done", threading.Event()).set()

    def _watch_exit(self, child_id: int, entry: dict[str, Any]) -> None:
        try:
            code = entry["handle"].wait()
        except Exception:
            return
        # 0.2.137: the child is gone but its pipes may still hold output.
        # Wait for the readers to reach EOF before announcing exit, so a JS
        # listener never sees the last line arrive after the terminal event.
        # The wait is bounded (a grandchild inheriting the pipe can delay EOF).
        drained = entry.get("pump_done") is not None and entry["pump_done"].wait(
            timeout=_STREAM_DRAIN_TIMEOUT_S)
        if not drained:
            LOGGER.debug("子进程 %s 已退出但输出流未在 %.1fs 内排空（仍发 exit）",
                         child_id, _STREAM_DRAIN_TIMEOUT_S)
        self._fire("process.exit", {"id": child_id, "exitCode": int(code)})

    def _fire(self, event: str, data: dict[str, Any]) -> None:
        """Emit from a reader thread. Never raises (0.2.30's discipline)."""
        try:
            if self._app is not None:
                self._app.bridge.emit(event, data)
        except Exception:
            pass

    def _child(self, raw: Any) -> tuple[int, dict[str, Any]]:
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise BridgeError("INVALID_PARAMS", f"id 必须是整数，得到 {raw!r}")
        with self._lock:
            entry = self._children.get(raw)
        if entry is None:
            raise BridgeError("NOT_FOUND", f"子进程不存在：{raw}（可能已结束并被回收，或从未启动）")
        return raw, entry

    def _poll(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        child_id, entry = self._child(kwargs.get("id", args[0] if args else None))
        code = entry["handle"].poll()
        if code is None:
            return {"running": True, "exitCode": None}
        # 0.2.137: do not reap while a reader is still mid-line — otherwise the
        # tail we return can miss the child's last output. A bounded wait makes
        # the normal case deterministic; a still-open pipe (inherited by a
        # grandchild) reports an honest draining state instead of losing data.
        pump_done = entry.get("pump_done")
        if pump_done is not None and not pump_done.wait(
                timeout=_POLL_DRAIN_TIMEOUT_S):
            return {"running": True, "draining": True, "exitCode": int(code)}
        with self._lock:
            self._children.pop(child_id, None)   # reap finished children
        result: dict[str, Any] = {"running": False, "exitCode": int(code)}
        # 0.2.81: the captured tail rides along when the child produced output
        # (omitted when empty, so poll's shape stays minimal for quiet children).
        if entry["stdout"]:
            result["stdout"] = "\n".join(entry["stdout"])
        if entry["stderr"]:
            result["stderr"] = "\n".join(entry["stderr"])
        return result

    def _kill(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        child_id, entry = self._child(kwargs.get("id", args[0] if args else None))
        try:
            killed = _kill_handle(entry["handle"])
        except Exception:
            killed = False
        with self._lock:
            self._children.pop(child_id, None)
        return {"killed": killed}

    # --- stdin (0.2.84) -------------------------------------------------------------------

    def _write_stdin(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        _child_id, entry = self._child(kwargs.get("id", args[0] if args else None))
        data = kwargs.get("data", args[1] if len(args) > 1 else None)
        if not isinstance(data, str):
            raise BridgeError("INVALID_PARAMS", f"data 必须是字符串，得到 {data!r}")
        stream = entry.get("stdin")
        if stream is None:
            raise BridgeError(
                "INVALID_PARAMS",
                "该子进程未以 stdin='pipe' 启动，没有可写的标准输入"
                "（spawn 时传 stdin: 'pipe'）",
            )
        payload = data.encode("utf-8")
        try:
            stream.write(payload)
            stream.flush()
        except (BrokenPipeError, OSError) as exc:
            raise BridgeError("PROCESS_FAILED", f"写入子进程标准输入失败：{exc}") from exc
        return {"written": len(payload)}

    def _close_stdin(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        _child_id, entry = self._child(kwargs.get("id", args[0] if args else None))
        stream = entry.get("stdin")
        if stream is None:
            return {"closed": False}
        try:
            stream.close()
        except Exception:
            pass
        entry["stdin"] = None
        return {"closed": True}