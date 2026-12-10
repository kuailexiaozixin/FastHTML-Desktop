"""0.2.4b — doctor.collect() now reports framework self-import + version.

Pre-0.2.4b, `forge doctor` only checked third-party dependencies (fastapi,
uvicorn, pywebview, fastmcp, pyinstaller, fasthtml, packaging). A broken or
partially-uninstalled *framework itself* (fasthtml_desktop) — the most
important thing for a desktop-app developer to know — was invisible.

0.2.4b adds:
  - ``data["framework"]``: the fasthtml_desktop import name + version (None when
    the package is missing or metadata is broken).
  - ``data["packages"]["fasthtml_desktop"]``: same value, so the existing
    "check every package" loop reports it on the same OK/-- line as the others.
  - run() returns 1 (not 0) when the framework itself is missing, so a CI
    job that gates on doctor's exit code catches a broken install; 0 only when
    the framework is importable and its version is known.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.commands.doctor import collect, run


def test_collect_reports_framework_self_import():
    data = collect()
    assert "framework" in data, "collect() must report the framework self-check"
    # The framework is installed (we are running inside it), so the version
    # must be a non-empty string, not None.
    assert data["framework"], "framework self-check must be non-None in a live install"


def test_collect_includes_framework_in_packages():
    data = collect()
    assert "fasthtml_desktop" in data["packages"], \
        "the framework itself must appear in the packages table"


def test_run_returns_1_when_framework_missing(monkeypatch):
    """When the framework is missing, run() must exit non-zero for CI gating."""
    import fasthtml_desktop.commands.doctor as doctor_mod

    # Simulate a broken install by making the self-check return None.
    real_collect = doctor_mod.collect
    def _broken_collect():
        data = real_collect()
        data["framework"] = None
        data["packages"]["fasthtml_desktop"] = None
        return data
    monkeypatch.setattr(doctor_mod, "collect", _broken_collect)

    class _Args:
        json_output = True
    # Capture stdout; we only care about the exit code.
    import io, contextlib
    with contextlib.redirect_stdout(io.StringIO()):
        rc = run(_Args())
    assert rc == 1, f"run() must return 1 when framework is missing, got {rc}"


def test_run_returns_0_when_framework_present(monkeypatch, capsys):
    class _Args:
        json_output = False
    rc = run(_Args())
    assert rc == 0, f"run() must return 0 when framework is present, got {rc}"
    out = capsys.readouterr().out
    assert "OK" in out, "the healthy framework line must print OK"
