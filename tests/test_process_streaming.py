"""0.2.81 — spawn streaming: live stdout/stderr/exit events for process children.

Spawned children now stream: each stdout/stderr LINE emits
process.stdout/process.stderr {id, line} through the bridge (daemon reader
threads), process.exit {id, exitCode} fires when the child ends, and poll
returns the captured tail (last 200 lines per stream) once exited.

The fake-handle tests are deterministic (bounded waits on events); one real
subprocess smoke test (guarded) proves actual pipe draining.

Each test is a mutation check: revert the 0.2.81 streaming and this file goes red.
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
        '[project]\nname="PS"\nslug="pst"\nversion="1.0.0"\n'
        'identifier="com.x.pst"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _StreamingChild:
    """A fake child with real byte streams + a controllable exit."""

    def __init__(self, stdout=b"", stderr=b"", exit_code=0, pid=4242):
        self.pid = pid
        self.stdout = io.BytesIO(stdout)
        self.stderr = io.BytesIO(stderr)
        self._exit_code = exit_code
        self._done = threading.Event()
        if exit_code is not None:
            self._done.set()
        self.killed = False

    def poll(self):
        return self._exit_code if self._done.is_set() else None

    def wait(self):
        self._done.wait()
        return self._exit_code

    def kill(self):
        self.killed = True
        self._exit_code = -9
        self._done.set()


class _Spawner:
    def __init__(self, child):
        self.child = child
        self.calls: list = []

    def __call__(self, argv, cwd, env, stdin_mode="devnull"):
        self.stdin_mode = stdin_mode
        self.calls.append((list(argv), cwd, env))
        return self.child


@pytest.fixture
def fake_git(monkeypatch):
    monkeypatch.setattr(shutil, "which",
                        lambda name: "/fake/bin/git" if name == "git" else None)


def _event_recorder(app, monkeypatch):
    events: list[tuple[str, dict]] = []
    counts = {"process.stdout": 0, "process.stderr": 0, "process.exit": 0}
    lock = threading.Lock()

    def _record(event, data, window=None):
        with lock:
            events.append((event, data))
            if event in counts:
                counts[event] += 1

    monkeypatch.setattr(app.bridge, "emit", _record)
    return events, counts


def _wait_for(predicate, timeout=5.0):
    """Poll *predicate* until true (bounded). Returns the final truth value."""
    import time as _time

    deadline = _time.monotonic() + timeout
    while _time.monotonic() < deadline:
        if predicate():
            return True
        _time.sleep(0.01)
    return predicate()


# --- fake-stream end-to-end ---------------------------------------------------------------

def test_spawn_streams_stdout_stderr_and_exit(settings, fake_git, monkeypatch):
    child = _StreamingChild(
        stdout=b"line1\nline2\npartial-no-newline",
        stderr=b"err1\nerr2\n",
        exit_code=0,
    )
    spawner = _Spawner(child)
    app = Application(settings, plugins=[ProcessPlugin(commands=["git"], spawner=spawner)])
    events, counts = _event_recorder(app, monkeypatch)

    spawned = app.bridge.call("process.spawn", {"command": "git", "args": ["log"]})
    assert spawned["ok"], spawned
    child_id = spawned["data"]["id"]

    assert _wait_for(lambda: counts["process.stdout"] == 3
                     and counts["process.stderr"] == 2
                     and counts["process.exit"] == 1), events

    stdout_lines = [d["line"] for e, d in events if e == "process.stdout"]
    stderr_lines = [d["line"] for e, d in events if e == "process.stderr"]
    exit_events = [d for e, d in events if e == "process.exit"]
    assert stdout_lines == ["line1", "line2", "partial-no-newline"], stdout_lines
    assert stderr_lines == ["err1", "err2"], stderr_lines
    assert exit_events == [{"id": child_id, "exitCode": 0}], exit_events
    assert all(d["id"] == child_id for _, d in events)

    # poll now reaps and returns the captured tail
    polled = app.bridge.call("process.poll", {"id": child_id})
    assert polled["data"]["running"] is False and polled["data"]["exitCode"] == 0, polled
    assert polled["data"]["stdout"] == "line1\nline2\npartial-no-newline", polled["data"]
    assert polled["data"]["stderr"] == "err1\nerr2", polled["data"]


def test_quiet_child_poll_has_no_tail_fields(settings, fake_git, monkeypatch):
    """A child that produced no output keeps poll's minimal shape (no tail keys)."""
    child = _StreamingChild(stdout=b"", stderr=b"", exit_code=0)
    app = Application(settings,
                      plugins=[ProcessPlugin(commands=["git"], spawner=_Spawner(child))])
    spawned = app.bridge.call("process.spawn", {"command": "git"})
    polled = app.bridge.call("process.poll", {"id": spawned["data"]["id"]})
    assert polled["data"] == {"running": False, "exitCode": 0}, polled["data"]


def test_broken_stream_does_not_break_spawn_or_poll(settings, fake_git):
    """A stream whose readline explodes must not take the child down with it."""
    class _Exploding:
        def readline(self, *a):
            raise RuntimeError("pipe broke")
    child = _StreamingChild(stdout=b"", stderr=b"", exit_code=0)
    child.stdout = _Exploding()
    app = Application(settings,
                      plugins=[ProcessPlugin(commands=["git"], spawner=_Spawner(child))])
    spawned = app.bridge.call("process.spawn", {"command": "git"})
    assert spawned["ok"], spawned
    polled = app.bridge.call("process.poll", {"id": spawned["data"]["id"]})
    assert polled["data"]["running"] is False, polled["data"]


def test_running_child_poll_has_no_tail(settings, fake_git):
    child = _StreamingChild(stdout=b"early\n", stderr=b"", exit_code=None)
    app = Application(settings,
                      plugins=[ProcessPlugin(commands=["git"], spawner=_Spawner(child))])
    spawned = app.bridge.call("process.spawn", {"command": "git"})
    polled = app.bridge.call("process.poll", {"id": spawned["data"]["id"]})
    assert polled["data"] == {"running": True, "exitCode": None}, polled["data"]
    child.kill()   # cleanup: reader threads are daemons bound to the fake streams


def test_closing_kills_streaming_children(settings, fake_git, monkeypatch):
    child = _StreamingChild(stdout=b"x\n", stderr=b"", exit_code=None)
    app = Application(settings,
                      plugins=[ProcessPlugin(commands=["git"], spawner=_Spawner(child))])
    _event_recorder(app, monkeypatch)
    app.bridge.call("process.spawn", {"command": "git"})
    app.plugins[0].on_event("closing")
    assert child.killed is True
    assert app.plugins[0]._children == {}


# --- real subprocess smoke (guarded) -----------------------------------------------------------

@pytest.mark.skipif(shutil.which("python") is None, reason="no python on PATH")
def test_real_python_child_streams_output(settings, monkeypatch):
    """A REAL child: its printed line streams through, exit event fires, poll tails."""
    app = Application(settings, plugins=[ProcessPlugin(commands=["python"])])
    events, counts = _event_recorder(app, monkeypatch)
    spawned = app.bridge.call(
        "process.spawn",
        {"command": "python", "args": ["-c", "import sys; print('stream-hello'); print('oops', file=sys.stderr)"]})
    assert spawned["ok"], spawned
    child_id = spawned["data"]["id"]
    assert _wait_for(lambda: counts["process.exit"] == 1), events
    stdout_lines = [d["line"] for e, d in events if e == "process.stdout"]
    assert "stream-hello" in stdout_lines, events
    polled = app.bridge.call("process.poll", {"id": child_id})
    assert polled["data"]["exitCode"] == 0, polled["data"]
    assert "stream-hello" in polled["data"].get("stdout", ""), polled["data"]