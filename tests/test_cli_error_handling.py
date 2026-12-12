"""0.2.25 — expected CLI failures must be a clean message, not a traceback.

Before 0.2.25, `forge dev` in a non-project directory (SettingsError) or a
second launch of a single-instance app (InstanceAlreadyRunning) raised a raw
traceback — 14 lines of stack for a user who only needed to know "which
directory to run in" / "the app is already running". `forge new` already used
the `[失败] {exc}` + exit 1 pattern (see _new); 0.2.25 extends the same
handling to every command from the CLI's outermost layer.

Only these two expected error types are converted; unexpected exceptions
still propagate, because a traceback IS the diagnostic signal there.

Each test is a mutation check: revert the 0.2.25 fix in cli.py and this file
goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.cli import main
from fasthtml_desktop.instance import InstanceAlreadyRunning
from fasthtml_desktop.settings import SettingsError


def test_dev_outside_project_is_a_clean_failure(tmp_path, monkeypatch, capsys):
    """No forge.toml anywhere above the cwd -> one line, exit 1, no traceback."""
    monkeypatch.chdir(tmp_path)
    # A nested dir with no forge.toml in its ancestry below tmp_path's parent.
    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    monkeypatch.chdir(nested)
    rc = main(["dev"])
    out = capsys.readouterr().out
    assert rc == 1, rc
    assert out.startswith("[失败]"), out
    assert "forge.toml" in out, out
    assert "Traceback" not in out, out
    assert out.count("\n") == 1, f"expected exactly one line, got {out!r}"


def test_instance_already_running_is_a_clean_failure(monkeypatch, capsys):
    """A double-launch of a single-instance app exits cleanly.

    0.2.73: dev startup goes through DefaultDevRunner, which lazily imports
    runtime.create_application — patch it there (the seam moved, intent same).
    """
    import fasthtml_desktop.commands.dev as dev
    import fasthtml_desktop.runtime as runtime_mod
    monkeypatch.setattr(dev, "find_project_root", lambda: None)
    monkeypatch.setattr(dev, "load_settings", lambda root: object())
    monkeypatch.setattr(
        runtime_mod, "create_application",
        lambda settings, asgi_app=None: _RaisingApp(),
    )
    rc = main(["dev"])
    out = capsys.readouterr().out
    assert rc == 1, rc
    assert out.startswith("[失败]"), out
    assert "Traceback" not in out, out


def test_settings_error_is_a_clean_failure(monkeypatch, capsys):
    import fasthtml_desktop.commands.dev as dev
    monkeypatch.setattr(dev, "find_project_root", lambda: None)
    monkeypatch.setattr(
        dev, "load_settings",
        lambda root: (_ for _ in ()).throw(SettingsError("配置文件损坏")),
    )
    rc = main(["dev"])
    out = capsys.readouterr().out
    assert rc == 1, rc
    assert out.startswith("[失败] 配置文件损坏"), out
    assert "Traceback" not in out, out


def test_unexpected_errors_still_propagate(monkeypatch):
    """A genuine bug must keep its traceback — the outermost catch is narrow."""
    import fasthtml_desktop.commands.dev as dev
    import fasthtml_desktop.runtime as runtime_mod
    monkeypatch.setattr(dev, "find_project_root", lambda: None)
    monkeypatch.setattr(dev, "load_settings", lambda root: object())
    monkeypatch.setattr(
        runtime_mod, "create_application",
        lambda settings, asgi_app=None: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    with pytest.raises(KeyboardInterrupt):
        main(["dev"])


def test_new_failure_still_clean(monkeypatch, capsys, tmp_path):
    """forge new's own handler already handled this; it still works (regression)."""
    monkeypatch.chdir(tmp_path)
    rc = main(["new", "bad/name"])
    out = capsys.readouterr().out
    assert rc == 1
    assert out.startswith("[失败]"), out
    assert "Traceback" not in out


class _RaisingApp:
    def run(self, *, dev=False, chrome=None, icon=None):
        raise InstanceAlreadyRunning("应用已经在运行")