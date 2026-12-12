"""0.2.84 — process.spawn stdin: opt-in pipe with writeStdin/closeStdin.

Spawned children can now take input: spawn with stdin="pipe" wires a writable
stdin; writeStdin feeds it; closeStdin delivers EOF. The default (no stdin
opt-in) keeps the 0.2.79 DEVNULL behaviour.

Each test is a mutation check: revert the 0.2.84 change and this file goes red.
"""
from __future__ import annotations

import io
import shutil
import threading

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import ProcessPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="PI"\nslug="pit"\nversion="1.0.0"\n'
        'identifier="com.x.pit"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def fake_git(monkeypatch):
    monkeypatch.setattr(shutil, "which",
                        lambda name: "/fake/bin/git" if name == "git" else None)


class _FakeChild:
    def __init__(self, pid=31337, stdin=None):
        self.pid = pid
        self.stdin = stdin
        self.stdout = io.BytesIO(b"")
        self.stderr = io.BytesIO(b"")
        self._exit = None
        self.killed = False

    def poll(self):
        return self._exit

    def wait(self):
        return self._exit if self._exit is not None else 0

    def kill(self):
        self.killed = True
        self._exit = -9


class _Spawner:
    def __init__(self, child):
        self.child = child
        self.calls: list[tuple] = []

    def __call__(self, argv, cwd, env, stdin_mode="devnull"):
        self.calls.append((list(argv), cwd, env, stdin_mode))
        return self.child


def _app(settings, spawner):
    return Application(settings,
                       plugins=[ProcessPlugin(commands=["git"], spawner=spawner)])


def _call(a, method, params=None):
    return a.bridge.call(method, params)


# --- the pipe lifecycle -----------------------------------------------------------------

def test_spawn_with_pipe_then_write_and_close(settings, fake_git):
    stdin_buf = io.BytesIO()
    child = _FakeChild(stdin=stdin_buf)
    spawner = _Spawner(child)
    app = _app(settings, spawner)

    spawned = _call(app, "process.spawn", {"command": "git", "stdin": "pipe"})
    assert spawned["ok"], spawned
    assert spawner.calls[0][3] == "pipe", spawner.calls   # mode reached the spawner

    child_id = spawned["data"]["id"]
    written = _call(app, "process.writeStdin", {"id": child_id, "data": "hello\n"})
    assert written["data"] == {"written": 6}, written
    assert stdin_buf.getvalue() == b"hello\n"

    closed = _call(app, "process.closeStdin", {"id": child_id})
    assert closed["data"] == {"closed": True}, closed
    assert stdin_buf.closed is True

    # after close, writes are refused (no pipe anymore)
    res = _call(app, "process.writeStdin", {"id": child_id, "data": "again"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_spawn_without_pipe_keeps_devnull(settings, fake_git):
    child = _FakeChild(stdin=None)    # DEVNULL children have no stdin stream
    spawner = _Spawner(child)
    app = _app(settings, spawner)
    spawned = _call(app, "process.spawn", {"command": "git"})
    assert spawned["ok"], spawned
    assert spawner.calls[0][3] == "devnull", spawner.calls
    res = _call(app, "process.writeStdin",
                {"id": spawned["data"]["id"], "data": "x"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "pipe" in res["error"]["message"], res["error"]
    # closeStdin on a pipeless child is an honest no-op
    assert _call(app, "process.closeStdin",
                 {"id": spawned["data"]["id"]})["data"] == {"closed": False}


def test_bad_stdin_mode_is_refused_before_spawn(settings, fake_git):
    spawner = _Spawner(_FakeChild())
    app = _app(settings, spawner)
    res = _call(app, "process.spawn", {"command": "git", "stdin": "socket"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "stdin" in res["error"]["message"], res["error"]
    assert spawner.calls == [], "no process may start with a bad stdin mode"


def test_write_stdin_bad_data_type_is_invalid_params(settings, fake_git):
    child = _FakeChild(stdin=io.BytesIO())
    app = _app(settings, _Spawner(child))
    spawned = _call(app, "process.spawn", {"command": "git", "stdin": "pipe"})
    res = _call(app, "process.writeStdin",
                {"id": spawned["data"]["id"], "data": 42})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_write_stdin_unknown_id_is_not_found(settings, fake_git):
    app = _app(settings, _Spawner(_FakeChild(stdin=io.BytesIO())))
    res = _call(app, "process.writeStdin", {"id": 999, "data": "x"})
    assert res["ok"] is False and res["error"]["code"] == "NOT_FOUND", res
    res2 = _call(app, "process.closeStdin", {"id": 999})
    assert res2["ok"] is False and res2["error"]["code"] == "NOT_FOUND", res2


def test_write_to_a_dead_pipe_is_process_failed(settings, fake_git):
    class _DeadPipe:
        def write(self, data):
            raise BrokenPipeError("pipe closed")

        def flush(self):
            pass

        def close(self):
            pass

    child = _FakeChild(stdin=_DeadPipe())
    app = _app(settings, _Spawner(child))
    spawned = _call(app, "process.spawn", {"command": "git", "stdin": "pipe"})
    res = _call(app, "process.writeStdin",
                {"id": spawned["data"]["id"], "data": "x"})
    assert res["ok"] is False and res["error"]["code"] == "PROCESS_FAILED", res


def test_utf8_data_is_encoded(settings, fake_git):
    stdin_buf = io.BytesIO()
    child = _FakeChild(stdin=stdin_buf)
    app = _app(settings, _Spawner(child))
    spawned = _call(app, "process.spawn", {"command": "git", "stdin": "pipe"})
    _call(app, "process.writeStdin",
          {"id": spawned["data"]["id"], "data": "你好\n"})
    assert stdin_buf.getvalue() == "你好\n".encode("utf-8")


# --- real subprocess (guarded) -----------------------------------------------------------

@pytest.mark.skipif(shutil.which("python") is None, reason="no python on PATH")
def test_real_child_reads_what_we_write(settings, monkeypatch):
    """End-to-end: write a line to a real child's stdin; its echo streams back."""
    app = Application(settings, plugins=[ProcessPlugin(commands=["python"])])
    events: list[tuple[str, dict]] = []
    exited = threading.Event()

    def _record(event, data, window=None):
        events.append((event, data))
        if event == "process.exit":
            exited.set()

    monkeypatch.setattr(app.bridge, "emit", _record)
    script = ("import sys; line = sys.stdin.readline();"
              " print('got:' + line.strip()); sys.stdout.flush()")
    spawned = app.bridge.call(
        "process.spawn",
        {"command": "python", "args": ["-c", script], "stdin": "pipe"})
    assert spawned["ok"], spawned
    child_id = spawned["data"]["id"]

    written = app.bridge.call("process.writeStdin",
                              {"id": child_id, "data": "hello-stdin\n"})
    assert written["ok"] and written["data"] == {"written": len(b"hello-stdin\n")}, written
    assert app.bridge.call("process.closeStdin", {"id": child_id})["data"] == {"closed": True}

    assert exited.wait(timeout=10.0), f"child never exited; events={events}"
    stdout_lines = [d["line"] for e, d in events if e == "process.stdout"]
    assert "got:hello-stdin" in stdout_lines, events
    polled = app.bridge.call("process.poll", {"id": child_id})
    assert polled["data"]["exitCode"] == 0, polled["data"]
    assert "got:hello-stdin" in polled["data"].get("stdout", ""), polled["data"]