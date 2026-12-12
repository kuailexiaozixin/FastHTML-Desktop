"""0.2.137 — process exit and reaping wait for stream drain.

`handle.wait()` returning means the child process is gone, NOT that its pipes
are empty: OS pipe buffers can still hold output, and a reader thread can be
mid-line. The previous code emitted ``process.exit`` and let ``poll`` reap at
that moment, so the last output could arrive AFTER the exit event or be
missing from the tail poll returns.

Pinned here: exit waits for both reader streams to reach EOF, and a poll of an
exited-but-not-drained child reports a draining state instead of reaping and
losing tail lines.
"""
from __future__ import annotations

import threading
import time

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import ProcessPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="PD"\nslug="pkt"\nversion="1.0.0"\n'
        'identifier="com.x.pdt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def fake_git(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which",
                        lambda name: "/fake/bin/git" if name == "git" else None)


class _LateStream:
    """A stream whose first line is still in flight when the child exits."""

    def __init__(self, line=b"late-line\n", delay_s=0.05):
        self._line = line
        self._delay = delay_s
        self._served = False

    def readline(self, *_a):
        if self._served:
            return b""
        time.sleep(self._delay)
        self._served = True
        return self._line


class _FastExitChild:
    """A child whose process end is signalled before its pipe is drained."""

    def __init__(self):
        self.pid = 7
        self.stdout = _LateStream()
        self.stderr = _LateStream(line=b"", delay_s=0.01)
        self._code = 0
        self._done = threading.Event()
        self._done.set()

    def poll(self):
        return self._code if self._done.is_set() else None

    def wait(self):
        self._done.wait()
        return self._code

    def kill(self):
        self._done.set()


class _Spawner:
    def __init__(self, child):
        self.child = child

    def __call__(self, argv, cwd, env, stdin_mode="devnull"):
        return self.child


def _recorder(app, monkeypatch):
    events: list[tuple[str, dict]] = []
    counts = {"process.stdout": 0, "process.exit": 0}
    lock = threading.Lock()

    def _record(event, data, window=None):
        with lock:
            events.append((event, data))
            if event in counts:
                counts[event] += 1

    monkeypatch.setattr(app.bridge, "emit", _record)
    return events, counts


def test_exit_event_waits_for_stdout_drain(settings, fake_git, monkeypatch):
    child = _FastExitChild()
    app = Application(settings, plugins=[ProcessPlugin(
        commands=["git"], spawner=_Spawner(child))])
    events, counts = _recorder(app, monkeypatch)
    spawned = app.bridge.call("process.spawn", {"command": "git"})
    assert spawned["ok"], spawned

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and counts["process.exit"] == 0:
        time.sleep(0.005)
    assert counts["process.exit"] == 1, events
    # The exit event may only fire AFTER the late line was already emitted.
    assert counts["process.stdout"] == 1, events
    exit_index = next(i for i, (e, _) in enumerate(events) if e == "process.exit")
    stdout_index = next(i for i, (e, _) in enumerate(events) if e == "process.stdout")
    assert stdout_index < exit_index, events


def test_poll_does_not_reap_before_streams_drain(settings, fake_git):
    child = _FastExitChild()
    app = Application(settings, plugins=[ProcessPlugin(
        commands=["git"], spawner=_Spawner(child))])
    spawned = app.bridge.call("process.spawn", {"command": "git"})
    assert spawned["ok"], spawned
    polled = app.bridge.call("process.poll", {"id": spawned["data"]["id"]})
    assert polled["ok"], polled
    data = polled["data"]
    if data.get("running") is True:      # a draining intermediate is honest
        assert data.get("draining") is True, data
    else:
        assert data.get("stdout") == "late-line", data