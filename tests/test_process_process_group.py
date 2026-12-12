"""0.2.138 — spawned children die with their process group/tree.

`closing` kills the direct child, but a child that spawns its own children
leaves those grandchildren running: the app exits and they keep the pipes,
files, or CPU. The docstring's "no orphans outliving the app" only covered
one level.

Pinned here:
  * the default spawner puts the child into its own process group
    (`start_new_session=True` on POSIX, `CREATE_NEW_PROCESS_GROUP` on Windows);
  * killing a spawned child performs a best-effort process-group/tree kill;
  * non-Popen handles (test doubles) keep the historical `handle.kill()` path.
"""
from __future__ import annotations

import os
import subprocess

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import ProcessPlugin
from fasthtml_desktop.settings import Settings
import fasthtml_desktop.plugins.process_plugin as pp


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="PG"\nslug="pgt"\nversion="1.0.0"\n'
        'identifier="com.x.pgt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def fake_git(monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which",
                        lambda name: "/fake/bin/git" if name == "git" else None)


class _FakePopen(subprocess.Popen):
    """A subprocess.Popen-shaped double: isinstance passes, no real process."""

    def __init__(self):  # noqa: B027 - deliberately bypass Popen.__init__
        self.pid = 4242
        self.killed = False

    def poll(self):
        return None

    def wait(self):
        return 0

    def kill(self):
        self.killed = True


def test_default_spawner_puts_the_child_in_its_own_group(monkeypatch):
    seen = {}

    def _popen(argv, **kwargs):
        seen.update(kwargs)
        return object()

    monkeypatch.setattr(subprocess, "Popen", _popen)
    pp._default_spawner(["git"], "/tmp", None, "devnull")

    if os.name == "posix":
        assert seen.get("start_new_session") is True, seen
    elif os.name == "nt":
        assert seen.get("creationflags") == subprocess.CREATE_NEW_PROCESS_GROUP, seen
    else:
        assert "start_new_session" not in seen and "creationflags" not in seen, seen


def test_closing_kills_the_process_group_of_a_real_popen(settings, fake_git, monkeypatch):
    calls: list[int] = []
    child = _FakePopen()

    class _Spawner:
        def __call__(self, argv, cwd, env, stdin_mode="devnull"):
            return child

    monkeypatch.setattr(pp, "_kill_process_group",
                        lambda pid: calls.append(pid) or True)
    app = Application(settings, plugins=[ProcessPlugin(
        commands=["git"], spawner=_Spawner())])
    spawned = app.bridge.call("process.spawn", {"command": "git"})
    assert spawned["ok"], spawned
    app.plugins[0].on_event("closing")
    assert child.killed is True, "the direct child must still be killed"
    assert calls == [child.pid], calls        # ...and its whole group/tree


def test_kill_command_kills_the_process_group(settings, fake_git, monkeypatch):
    calls: list[int] = []
    child = _FakePopen()

    class _Spawner:
        def __call__(self, argv, cwd, env, stdin_mode="devnull"):
            return child

    monkeypatch.setattr(pp, "_kill_process_group",
                        lambda pid: calls.append(pid) or True)
    app = Application(settings, plugins=[ProcessPlugin(
        commands=["git"], spawner=_Spawner())])
    spawned = app.bridge.call("process.spawn", {"command": "git"})
    child_id = spawned["data"]["id"]
    res = app.bridge.call("process.kill", {"id": child_id})
    assert res["ok"] and res["data"] == {"killed": True}, res
    assert calls == [child.pid], calls


def test_non_popen_handles_do_not_touch_the_process_group(monkeypatch):
    """Test doubles (and other spawner-provided handles) stay on the old path."""
    called: list[int] = []
    monkeypatch.setattr(pp, "_kill_process_group",
                        lambda pid: called.append(pid) or False)

    class _Fake:
        pid = 7
        killed = False

        def kill(self):
            self.killed = True

    handle = _Fake()
    assert pp._kill_handle(handle) is True
    assert handle.killed is True
    assert called == [], called


def test_group_kill_failure_falls_back_to_direct_kill(monkeypatch):
    class _FakePopenLocal(subprocess.Popen):
        def __init__(self):
            self.pid = 9
            self.killed = False

        def kill(self):
            self.killed = True

    monkeypatch.setattr(pp, "_kill_process_group", lambda pid: False)
    handle = _FakePopenLocal()
    assert pp._kill_handle(handle) is True
    assert handle.killed is True