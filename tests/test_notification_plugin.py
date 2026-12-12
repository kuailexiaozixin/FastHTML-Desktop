"""0.2.59 — the third official plugin: notifications (Tauri notification parity).

Before 0.2.59 the framework had no way to raise a native OS notification from
Python — the capability Tauri's `notification` plugin provides and desktop apps
constantly need (background work finished, error worth a human's attention).

NotificationPlugin (namespace `notify`) is stdlib-only and HONEST about the
platform:

    notify.capability           -> {"available": bool, "backend": str}
    notify.send {title, body?}  -> {"sent": true, "backend": str}

* Windows  — a real toast via PowerShell `ToastNotification` (no dependency);
* Linux    — `notify-send` when libnotify is present;
* macOS    — `osascript -e 'display notification ...'`;
* a missing toolchain → NOTIFY_BACKEND_MISSING, never a silent no-op (a
  notification the user never sees is the worst outcome: the app believes it
  told them something);
* the capability probe and the send path share ONE backend decision so they can
  never disagree.

Safety/diagnostics pinned by tests:
  * a non-string/empty title is INVALID_PARAMS with a plugin-level message;
  * a subprocess failure folds into NOTIFY_FAILED — never raising into the
    caller (the 0.2.30 GUI-callback lesson);
  * title/body are single-quoted per the backend's escaping rules; the Linux
    path passes whole argv, so there is no template-expansion surface;
  * gating rides the SAME core_api mechanism (`[]` hides, ["notify"] grants,
    a narrowed window cannot reach it).

Each test is a mutation check: revert the 0.2.59 plugin and this file goes red.
"""
from __future__ import annotations

import platform
import subprocess
import types

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import NotificationPlugin
from fasthtml_desktop.plugins import notification_plugin as np_mod
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="NT"\nslug="ntt"\nversion="1.0.0"\n'
        'identifier="com.x.ntt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def app(settings):
    a = Application(settings, plugins=[NotificationPlugin()])
    a.storage.initialize()
    return a


def _call(app, method, params=None):
    return app.bridge.call(method, params)


class _Result:
    def __init__(self, returncode=0, stdout=b"", stderr=b""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


# --- the platform backends ---------------------------------------------------------

@pytest.fixture
def linux_backend(monkeypatch):
    monkeypatch.setattr(np_mod, "_find", lambda exe: exe == "notify-send")
    monkeypatch.setattr(platform, "system", lambda: "Linux")


@pytest.fixture
def macos_backend(monkeypatch):
    monkeypatch.setattr(np_mod, "_find", lambda exe: exe == "osascript")
    monkeypatch.setattr(platform, "system", lambda: "Darwin")


@pytest.fixture
def windows_backend(monkeypatch):
    monkeypatch.setattr(np_mod, "_find", lambda exe: exe == "powershell.exe")
    monkeypatch.setattr(platform, "system", lambda: "Windows")


def test_capability_reports_linux_backend(app, linux_backend):
    cap = _call(app, "notify.capability")
    assert cap["ok"], cap
    # 0.2.114: only the Linux route can report a button click (--wait).
    # 0.2.117: only the Linux route accepts an icon (-i).
    assert cap["data"] == {"available": True, "backend": "linux-notify-send",
                           "actions": True, "icon": True}, cap


def test_capability_reports_macos_backend(app, macos_backend):
    cap = _call(app, "notify.capability")
    assert cap["data"]["backend"] == "macos-applescript", cap
    assert cap["data"]["actions"] is False, cap


def test_capability_reports_windows_backend(app, windows_backend):
    cap = _call(app, "notify.capability")
    assert cap["data"]["backend"] == "windows-toast", cap
    assert cap["data"]["actions"] is False, cap


def test_capability_reports_unavailable(app, monkeypatch):
    monkeypatch.setattr(np_mod, "_find", lambda exe: False)
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    cap = _call(app, "notify.capability")
    assert cap["data"] == {"available": False, "backend": "", "actions": False,
                           "icon": False}, cap


# --- send --------------------------------------------------------------------------------

def test_linux_send_uses_notify_send(app, linux_backend, monkeypatch):
    seen = {}

    def _fake_run(argv, **kw):
        seen.update(argv=argv)
        return _Result()

    monkeypatch.setattr(np_mod.subprocess, "run", _fake_run)
    out = _call(app, "notify.send", {"title": "构建完成", "body": "3 个文件已更新"})
    assert out["ok"] and out["data"]["sent"] is True, out
    assert seen["argv"][0] == "notify-send", seen
    assert "构建完成" in seen["argv"] and "3 个文件已更新" in seen["argv"]


def test_linux_send_without_body(app, linux_backend, monkeypatch):
    seen = {}
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: seen.update(argv=argv) or _Result())
    out = _call(app, "notify.send", {"title": "只有标题"})
    assert out["ok"], out
    assert seen["argv"] == ["notify-send", "只有标题"], seen


def test_macos_send_quotes_and_escapes(app, macos_backend, monkeypatch):
    seen = {}
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: seen.update(argv=argv) or _Result())
    out = _call(app, "notify.send", {"title": 'He said "hi"', "body": "line\\nnext"})
    assert out["ok"], out
    script = seen["argv"][-1]
    assert "osascript" in seen["argv"][0]
    # the double quote is escaped for AppleScript; the backslash doubled
    assert '\\"hi\\"' in script or '\\"' in script, script
    assert "display notification" in script


def test_windows_send_builds_a_toast(app, windows_backend, monkeypatch):
    seen = {}
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: seen.update(argv=argv) or _Result())
    out = _call(app, "notify.send", {"title": "Done", "body": "2 files"})
    assert out["ok"] and out["data"]["backend"] == "windows-toast", out
    script = seen["argv"][-1]
    assert "ToastText02" in script, script
    assert "powershell.exe" in seen["argv"][0]


def test_quote_injection_is_not_passed_through(app, windows_backend, monkeypatch):
    """A quote in the title must be doubled (PowerShell single-quote escape),
    not smuggled into the toast script as a syntax break."""
    seen = {}
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: seen.update(argv=argv) or _Result())
    _call(app, "notify.send", {"title": "it's done", "body": "x"})
    assert "it''s done" in seen["argv"][-1], seen["argv"][-1]


def test_no_toolchain_is_a_diagnosable_error(app, monkeypatch):
    monkeypatch.setattr(np_mod, "_find", lambda exe: False)
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    res = _call(app, "notify.send", {"title": "任何"})
    assert res["ok"] is False, res
    assert res["error"]["code"] == "NOTIFY_BACKEND_MISSING", res["error"]
    # and the error says WHICH tool was expected
    assert "notify-send" in res["error"]["message"], res["error"]


def test_a_subprocess_failure_is_folded(app, linux_backend, monkeypatch):
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: _Result(returncode=1, stderr=b"display not found"))
    res = _call(app, "notify.send", {"title": "x"})
    assert res["ok"] is False and res["error"]["code"] == "NOTIFY_FAILED", res
    assert "非零" in res["error"]["message"], res["error"]


def test_a_timeout_is_folded(app, linux_backend, monkeypatch):
    def _boom(argv, **kw):
        raise subprocess.TimeoutExpired(argv, 15)
    monkeypatch.setattr(np_mod.subprocess, "run", _boom)
    res = _call(app, "notify.send", {"title": "x"})
    assert res["ok"] is False and res["error"]["code"] == "NOTIFY_FAILED", res


# --- validation ---------------------------------------------------------------------

@pytest.mark.parametrize("bad", [None, "", "   ", 42, ["a"]])
def test_bad_title_is_invalid_params(app, linux_backend, bad):
    res = _call(app, "notify.send", {"title": bad})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "title" in res["error"]["message"], res["error"]


@pytest.mark.parametrize("bad", [42, ["a"]])
def test_bad_body_is_invalid_params(app, linux_backend, bad):
    res = _call(app, "notify.send", {"title": "ok", "body": bad})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_none_body_is_treated_as_empty(app, linux_backend, monkeypatch):
    seen = {}
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: seen.update(argv=argv) or _Result())
    out = _call(app, "notify.send", {"title": "ok", "body": None})
    assert out["ok"], out
    assert seen["argv"] == ["notify-send", "ok"], seen


# --- action buttons (0.2.114): Linux reports the click; others refuse honestly -----------

def test_linux_send_with_action_reports_the_clicked_id(app, linux_backend, monkeypatch):
    seen = {}

    def _fake_run(argv, **kw):
        seen.update(argv=argv)
        return _Result(stdout=b"approve\n")

    monkeypatch.setattr(np_mod.subprocess, "run", _fake_run)
    out = _call(app, "notify.send", {
        "title": "部署完成？",
        "actions": [{"id": "approve", "title": "批准"},
                    {"id": "reject", "title": "拒绝"}],
    })
    assert out["ok"], out
    assert out["data"] == {"sent": True, "backend": "linux-notify-send",
                           "action": "approve"}, out
    assert "--wait" in seen["argv"], seen
    assert "approve=批准" in seen["argv"] and "reject=拒绝" in seen["argv"], seen


def test_linux_send_with_actions_dismissed_reports_no_action(app, linux_backend, monkeypatch):
    """notify-send prints nothing when the notification is closed: action=None."""
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: _Result(stdout=b""))
    out = _call(app, "notify.send", {
        "title": "T", "actions": [{"id": "ok", "title": "好的"}]})
    assert out["ok"] and out["data"]["action"] is None, out


def test_linux_send_without_actions_still_blocks_on_nothing(app, linux_backend, monkeypatch):
    """No actions requested: plain fire-and-forget argv, action key present-null."""
    seen = {}

    def _fake_run(argv, **kw):
        seen.update(argv=argv)
        return _Result()

    monkeypatch.setattr(np_mod.subprocess, "run", _fake_run)
    out = _call(app, "notify.send", {"title": "T"})
    assert out["data"] == {"sent": True, "backend": "linux-notify-send",
                           "action": None}, out
    assert "--wait" not in seen["argv"], seen


@pytest.mark.parametrize("backend_fixture", ["windows_backend", "macos_backend"])
def test_actions_on_a_non_reporting_backend_are_refused(app, backend_fixture, monkeypatch, request):
    """Asking a fire-and-forget backend for buttons must fail diagnostically,
    never silently drop the buttons (this plugin's founding honesty rule)."""
    request.getfixturevalue(backend_fixture)
    ran = []
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: ran.append(argv) or _Result())
    monkeypatch.setattr(np_mod, "_find", lambda exe: True)
    out = _call(app, "notify.send", {
        "title": "T", "actions": [{"id": "ok", "title": "好的"}]})
    assert out["ok"] is False, out
    assert out["error"]["code"] == "NOTIFY_ACTIONS_UNSUPPORTED", out
    assert ran == [], "no subprocess may run for an unsupported request"


@pytest.mark.parametrize("bad", [
    "approve",                                            # not a list
    [{"id": "a", "title": "A"}, {"id": "a", "title": "B"}],  # duplicate id
    [{"id": "a=b", "title": "A"}],                        # '=' in id breaks id=label
    [{"id": "a b", "title": "A"}],                        # whitespace in id
    [{"id": "", "title": "A"}],                           # empty id
    [{"id": "a", "title": ""}],                           # empty title
    [{"id": "a"}],                                        # missing title
    [{"title": "A"}],                                     # missing id
    ["approve"],                                          # entry not a dict
    [{"id": "1", "title": "1"}, {"id": "2", "title": "2"},
     {"id": "3", "title": "3"}, {"id": "4", "title": "4"}],  # > 3 actions
])
def test_bad_actions_are_invalid_params(app, linux_backend, monkeypatch, bad):
    ran = []
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: ran.append(argv) or _Result())
    out = _call(app, "notify.send", {"title": "T", "actions": bad})
    assert out["ok"] is False and out["error"]["code"] == "INVALID_PARAMS", (bad, out)
    assert "actions" in out["error"]["message"], out["error"]
    assert ran == [], "validation happens before any backend runs"


# --- notification icon (0.2.117): Linux-only, like actions on the honesty rule ------------

def test_linux_send_with_icon_passes_it_to_notify_send(app, linux_backend, monkeypatch):
    seen = {}

    def _fake_run(argv, **kw):
        seen.update(argv=argv)
        return _Result()

    monkeypatch.setattr(np_mod.subprocess, "run", _fake_run)
    out = _call(app, "notify.send", {"title": "完成", "icon": "dialog-ok"})
    assert out["ok"] and out["data"]["sent"] is True, out
    assert seen["argv"][:3] == ["notify-send", "-i", "dialog-ok"], seen
    assert "完成" in seen["argv"], seen


def test_linux_send_without_icon_has_no_icon_flag(app, linux_backend, monkeypatch):
    seen = {}

    def _fake_run(argv, **kw):
        seen.update(argv=argv)
        return _Result()

    monkeypatch.setattr(np_mod.subprocess, "run", _fake_run)
    out = _call(app, "notify.send", {"title": "T"})
    assert out["ok"], out
    assert "-i" not in seen["argv"], seen


@pytest.mark.parametrize("backend_fixture", ["windows_backend", "macos_backend"])
def test_icon_on_a_non_supporting_backend_is_refused(app, backend_fixture, monkeypatch, request):
    """An icon the mechanism cannot show must be refused, never silently dropped."""
    request.getfixturevalue(backend_fixture)
    ran = []
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: ran.append(argv) or _Result())
    monkeypatch.setattr(np_mod, "_find", lambda exe: True)
    out = _call(app, "notify.send", {"title": "T", "icon": "dialog-ok"})
    assert out["ok"] is False, out
    assert out["error"]["code"] == "NOTIFY_ICON_UNSUPPORTED", out
    assert ran == [], "no subprocess may run for an unsupported request"


@pytest.mark.parametrize("bad", [42, "", "   ", ["/tmp/x.png"], True])
def test_bad_icon_is_invalid_params(app, linux_backend, monkeypatch, bad):
    ran = []
    monkeypatch.setattr(np_mod.subprocess, "run",
                        lambda argv, **kw: ran.append(argv) or _Result())
    out = _call(app, "notify.send", {"title": "T", "icon": bad})
    assert out["ok"] is False and out["error"]["code"] == "INVALID_PARAMS", (bad, out)
    assert "icon" in out["error"]["message"], out["error"]
    assert ran == [], "validation happens before any backend runs"


def test_capability_icon_flag_follows_the_backend(app, macos_backend):
    cap = _call(app, "notify.capability")
    assert cap["data"]["icon"] is False, cap


def test_icon_and_actions_combine_on_linux(app, linux_backend, monkeypatch):
    seen = {}

    def _fake_run(argv, **kw):
        seen.update(argv=argv)
        return _Result(stdout=b"ok\n")

    monkeypatch.setattr(np_mod.subprocess, "run", _fake_run)
    out = _call(app, "notify.send", {
        "title": "确认？", "icon": "dialog-question",
        "actions": [{"id": "ok", "title": "确定"}]})
    assert out["ok"] and out["data"]["action"] == "ok", out
    assert "--wait" in seen["argv"] and "-i" in seen["argv"], seen
    assert "ok=确定" in seen["argv"] and "dialog-question" in seen["argv"], seen


# --- capability gating -------------------------------------------------------------------

def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[NotificationPlugin()], core_api=[])
    res = app.bridge.call("notify.send", {"title": "x"})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings, linux_backend, monkeypatch):
    app = Application(settings, plugins=[NotificationPlugin()], core_api=["notify"])
    monkeypatch.setattr(np_mod.subprocess, "run", lambda argv, **kw: _Result())
    assert app.bridge.call("notify.send", {"title": "x"})["ok"] is True


def test_per_window_narrowing_hides_the_plugin(settings, linux_backend, monkeypatch):
    app = Application(settings, plugins=[NotificationPlugin()])
    monkeypatch.setattr(np_mod.subprocess, "run", lambda argv, **kw: _Result())
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("notify.send", {"title": "x"}, window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("notify.send", {"title": "x"}, window="main")["ok"] is True


# --- plugin identity --------------------------------------------------------------------------

def test_plugin_exposes_both_commands(settings):
    app = Application(settings, plugins=[NotificationPlugin()])
    assert "notify" in app.plugin_names
    assert {"notify.send", "notify.capability"} <= set(app.bridge.methods)


def test_plugins_are_exported_from_the_package():
    from fasthtml_desktop.plugins import ClipboardPlugin, NotificationPlugin, SqlitePlugin
    assert [p.name for p in (SqlitePlugin, ClipboardPlugin, NotificationPlugin)] == \
        ["sql", "clipboard", "notify"]