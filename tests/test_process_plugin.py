"""0.2.79 — the twelfth official plugin: scoped subprocesses (process).

Before 0.2.79 the app's JavaScript had no child-process capability. A
subprocess surface is the most dangerous a framework can expose, so this
plugin follows Tauri's model — an explicit command allowlist:

  * deny-by-default: no commands declared -> everything refused;
  * not-allowlisted -> COMMAND_NOT_ALLOWED before any process is created;
  * bare names only (no path separators in the allowlist or the request);
  * no shell: argv vectors only;
  * cwd confined to the app data dir; run() bounded by a timeout;
  * children killed on `closing` (no orphans).

The runner/spawner are injected, so no test spawns a real process.

Each test is a mutation check: revert the 0.2.79 change and this file goes red.
"""
from __future__ import annotations

import shutil
import subprocess

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import ProcessPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="PR"\nslug="prt"\nversion="1.0.0"\n'
        'identifier="com.x.prt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _Recorder:
    """A fake synchronous runner: records argv/cwd/env/timeout, returns canned."""
    def __init__(self, result=(0, b"out", b"err")):
        self.result = result
        self.calls: list[tuple] = []

    def __call__(self, argv, cwd, env, timeout_s):
        self.calls.append((list(argv), cwd, env, timeout_s))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class _FakeChild:
    def __init__(self, pid=4242, exit_code=None):
        self.pid = pid
        self._exit = exit_code
        self.killed = False

    def poll(self):
        return self._exit

    def kill(self):
        self.killed = True
        self._exit = -9


class _Spawner:
    def __init__(self, child=None):
        self.child = child if child is not None else _FakeChild()
        self.calls: list[tuple] = []

    def __call__(self, argv, cwd, env, stdin_mode="devnull"):
        self.stdin_mode = stdin_mode
        self.calls.append((list(argv), cwd, env))
        return self.child


@pytest.fixture
def fake_git(monkeypatch):
    """Make shutil.which resolve 'git' (and only git) to a fake path."""
    monkeypatch.setattr(shutil, "which",
                        lambda name: "/fake/bin/git" if name == "git" else None)


def _app(settings, plugin):
    return Application(settings, plugins=[plugin])


def _call(a, method, params=None):
    return a.bridge.call(method, params)


# --- run() happy path -----------------------------------------------------------------

def test_run_happy_path(settings, fake_git):
    rec = _Recorder(result=(0, b"clean tree\n", b""))
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "git", "args": ["status"]})
    assert res["ok"], res
    assert res["data"] == {"code": 0, "stdout": "clean tree\n", "stderr": ""}, res
    argv, cwd, env, timeout = rec.calls[0]
    assert argv == ["/fake/bin/git", "status"], argv
    assert timeout == 10.0
    assert cwd == str(settings.app_data_dir.resolve())


def test_run_passes_cwd_env_timeout(settings, fake_git):
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    _call(app, "process.run",
          {"command": "git", "args": [], "cwd": "work/sub",
           "env": {"X": "1"}, "timeoutS": 3})
    argv, cwd, env, timeout = rec.calls[0]
    assert cwd.endswith("work/sub") or cwd.endswith("work\\sub"), cwd
    assert env == {"X": "1"} and timeout == 3.0


def test_run_nonzero_exit_is_data_not_an_rpc_error(settings, fake_git):
    rec = _Recorder(result=(2, b"", b"usage error"))
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "git"})
    assert res["ok"] and res["data"]["code"] == 2 and res["data"]["stderr"] == "usage error", res


def test_run_timeout_is_process_timeout(settings, fake_git):
    rec = _Recorder(result=subprocess.TimeoutExpired(cmd=["git"], timeout=10))
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "git"})
    assert res["ok"] is False and res["error"]["code"] == "PROCESS_TIMEOUT", res


def test_run_spawn_oserror_is_process_failed(settings, fake_git):
    rec = _Recorder(result=OSError("cannot exec"))
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "git"})
    assert res["ok"] is False and res["error"]["code"] == "PROCESS_FAILED", res


# --- allowlist enforcement -------------------------------------------------------------

def test_no_allowlist_refuses_everything(settings, fake_git):
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(runner=rec))   # no commands declared
    res = _call(app, "process.run", {"command": "git"})
    assert res["ok"] is False and res["error"]["code"] == "COMMAND_NOT_ALLOWED", res
    assert rec.calls == [], "no process may be created without an allowlist"


def test_not_allowlisted_is_refused_before_transport(settings, fake_git):
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "ffmpeg"})
    assert res["ok"] is False and res["error"]["code"] == "COMMAND_NOT_ALLOWED", res
    assert rec.calls == []


def test_allowlist_entry_with_a_path_separator_is_refused_at_construction():
    for bad in ("/bin/sh", "bin\\git", "a/b"):
        with pytest.raises(ValueError, match="裸命令名"):
            ProcessPlugin(commands=[bad])


def test_command_name_with_a_separator_is_refused(settings, fake_git):
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "/usr/bin/git"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert rec.calls == []


def test_allowlisted_but_not_on_path_is_command_not_found(settings, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "git"})
    assert res["ok"] is False and res["error"]["code"] == "COMMAND_NOT_FOUND", res
    assert rec.calls == []


def test_command_matching_is_case_insensitive(settings, fake_git):
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    assert _call(app, "process.run", {"command": "GIT"})["ok"] is True
    assert rec.calls[0][0][0] == "/fake/bin/git"


# --- validation ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad_args", [["a", 2], "status", 42, {"a": 1}])
def test_bad_args_are_invalid_params(settings, fake_git, bad_args):
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "git", "args": bad_args})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert rec.calls == []


@pytest.mark.parametrize("bad_timeout", [0, -1, 31, "soon", True])
def test_bad_timeout_is_invalid_params(settings, fake_git, bad_timeout):
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run",
                {"command": "git", "timeoutS": bad_timeout})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert rec.calls == []


def test_bad_env_is_invalid_params(settings, fake_git):
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "git", "env": {"X": 5}})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert rec.calls == []


def test_cwd_outside_the_data_dir_is_refused(settings, fake_git):
    rec = _Recorder()
    app = _app(settings, ProcessPlugin(commands=["git"], runner=rec))
    res = _call(app, "process.run", {"command": "git", "cwd": "../outside"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert rec.calls == []


# --- spawn / poll / kill -----------------------------------------------------------------------

def test_spawn_poll_kill_round_trip(settings, fake_git):
    child = _FakeChild(pid=777, exit_code=None)
    spawner = _Spawner(child)
    app = _app(settings, ProcessPlugin(commands=["git"], spawner=spawner))
    spawned = _call(app, "process.spawn", {"command": "git", "args": ["log"]})
    assert spawned["ok"] and spawned["data"] == {"id": 1, "pid": 777}, spawned
    assert _call(app, "process.poll", {"id": 1})["data"] == {"running": True, "exitCode": None}
    assert _call(app, "process.kill", {"id": 1})["data"] == {"killed": True}
    assert child.killed is True
    # after kill the child is forgotten
    res = _call(app, "process.poll", {"id": 1})
    assert res["ok"] is False and res["error"]["code"] == "NOT_FOUND", res


def test_poll_reaps_finished_children(settings, fake_git):
    child = _FakeChild(pid=1, exit_code=0)
    spawner = _Spawner(child)
    app = _app(settings, ProcessPlugin(commands=["git"], spawner=spawner))
    _call(app, "process.spawn", {"command": "git"})
    assert _call(app, "process.poll", {"id": 1})["data"] == {"running": False, "exitCode": 0}
    # reaped: a second poll is NOT_FOUND
    assert _call(app, "process.poll", {"id": 1})["ok"] is False


def test_closing_kills_children(settings, fake_git):
    child = _FakeChild(pid=1, exit_code=None)
    app = _app(settings, ProcessPlugin(commands=["git"], spawner=_Spawner(child)))
    _call(app, "process.spawn", {"command": "git"})
    plugin = app.plugins[0]
    plugin.on_event("closing")
    assert child.killed is True
    assert plugin._children == {}


def test_poll_unknown_id_is_not_found(settings, fake_git):
    app = _app(settings, ProcessPlugin(commands=["git"], spawner=_Spawner()))
    res = _call(app, "process.poll", {"id": 999})
    assert res["ok"] is False and res["error"]["code"] == "NOT_FOUND", res


def test_poll_bad_id_is_invalid_params(settings, fake_git):
    app = _app(settings, ProcessPlugin(commands=["git"], spawner=_Spawner()))
    res = _call(app, "process.poll", {"id": "one"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


# --- capability + gating ------------------------------------------------------------------------

def test_capability_lists_the_allowlist(settings):
    app = _app(settings, ProcessPlugin(commands=["git", "ffmpeg"]))
    cap = _call(app, "process.capability")
    assert cap["data"] == {"available": True, "commands": ["git", "ffmpeg"]}, cap


def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[ProcessPlugin(commands=["git"])], core_api=[])
    res = app.bridge.call("process.run", {"command": "git"})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings, fake_git):
    app = Application(settings,
                      plugins=[ProcessPlugin(commands=["git"], runner=_Recorder())],
                      core_api=["process"])
    assert app.bridge.call("process.capability")["ok"] is True


def test_per_window_narrowing_hides_the_plugin(settings):
    app = _app(settings, ProcessPlugin(commands=["git"], runner=_Recorder()))
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("process.capability", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("process.capability", window="main")["ok"] is True


def test_plugin_exposes_all_commands(settings):
    app = _app(settings, ProcessPlugin(commands=["git"], runner=_Recorder()))
    assert "process" in app.plugin_names
    assert {"process.capability", "process.run", "process.spawn",
            "process.poll", "process.kill"} <= set(app.bridge.methods)