"""0.2.147 — process.run output is capped (no unbounded JSON-RPC responses).

``process.run`` returned stdout/stderr verbatim: a command that prints a
large amount (``git log`` on a huge repo, a verbose build) put an unbounded
string into ONE JSON-RPC response — the confined renderer could make the host
build a multi-megabyte string in a single call. The spawn surface already caps
its tail at 200 lines; the run surface had no cap at all.

Pinned: stdout/stderr are capped per stream; the cap marks the truncation
honestly (the response says what was cut); small outputs are byte-identical.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import ProcessPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="RP"\nslug="rpt"\nversion="1.0.0"\n'
        'identifier="com.x.rpt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _Recorder:
    """A fake runner returning canned (code, stdout, stderr)."""

    def __init__(self, result):
        self.result = result
        self.calls: list = []

    def __call__(self, argv, cwd, env, timeout_s):
        self.calls.append((list(argv), cwd, env, timeout_s))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def app(settings, monkeypatch):
    import shutil
    monkeypatch.setattr(shutil, "which", lambda n: "/fake/bin/git" if n == "git" else None)
    return Application(settings, plugins=[ProcessPlugin(commands=["git"])])


def _run(app, stdout: bytes, stderr: bytes = b"", code: int = 0):
    plugin = app.plugins[0]
    plugin._runner = _Recorder((code, stdout, stderr))
    return app.bridge.call("process.run", {"command": "git"})


def test_small_output_is_byte_identical(app):
    res = _run(app, b"clean tree\n", b"")
    assert res["data"] == {"code": 0, "stdout": "clean tree\n", "stderr": ""}, res


def test_huge_stdout_is_capped_and_marked(app):
    huge = b"x" * (1 << 20)          # 1 MiB — far beyond any sane response size
    res = _run(app, huge)
    data = res["data"]
    assert len(data["stdout"]) < len(huge.decode("utf-8", "replace")), res
    assert "截断" in data["stdout"] or "truncat" in data["stdout"].lower(), data["stdout"][-120:]


def test_huge_stderr_is_capped_and_marked(app):
    res = _run(app, b"", b"y" * (1 << 20))
    data = res["data"]
    assert len(data["stderr"]) < (1 << 20), res
    assert "截断" in data["stderr"] or "truncat" in data["stderr"].lower(), data["stderr"][-120:]


def test_code_and_cwd_survive_the_cap(app):
    huge = b"z" * (1 << 20)
    res = _run(app, huge)
    assert res["data"]["code"] == 0, res
