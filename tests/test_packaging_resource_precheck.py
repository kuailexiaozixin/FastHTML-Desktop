"""0.2.39 — _windows/_linux must pre-check their packaging resources.

Before 0.2.39, _windows generated the Inno Setup script and handed it to ISCC
with NO pre-check, and _linux validated its executable but not its icon. A
missing logo.ico / logo.png therefore surfaced as an opaque tool-stage error
(e.g. ISCC's "Cannot open file") long after the fact — while create_spec() has
since 0.2.0 raised a clear `缺少打包图标` up front, and _macos has `缺少 DMG 资源`.
Two layers of the same framework disagreed about when to check.

0.2.39 adds the same up-front pre-check to _windows (executable + icon) and
_linux (icon), keeping the three packaging paths consistent.

Each test is a mutation check: revert the 0.2.39 fix in pkg/installer.py and
this file goes red.
"""
from __future__ import annotations

import types
from pathlib import Path

import pytest

import fasthtml_desktop.pkg.installer as inst
from fasthtml_desktop.pkg.installer import PackagingError


def _settings(asset_dir: Path):
    s = types.SimpleNamespace()
    s.project = types.SimpleNamespace(
        name="A", slug="a", version="1.0", developer="D",
        description="d", website="", windows_app_id="AAAA-BBBB",
    )
    s.asset_dir = asset_dir
    return s


class _FakePlatform:
    def __init__(self, name, machine="x86_64"):
        self._name = name
        self._machine = machine

    def system(self):
        return self._name

    def machine(self):
        return self._machine


@pytest.fixture
def no_iscc(monkeypatch):
    monkeypatch.setattr(inst, "_find_iscc", lambda: Path("ISCC.exe"))
    # Never actually invoke the toolchain.
    monkeypatch.setattr(
        inst, "_run",
        lambda cmd, root: type("R", (), {"returncode": 0})(),
    )


# --- _windows ----------------------------------------------------------------

def test_windows_missing_icon_is_prechecked(tmp_path, no_iscc, monkeypatch):
    monkeypatch.setattr(inst, "platform", _FakePlatform("Windows", "AMD64"))
    s = _settings(tmp_path / "assets")
    s.asset_dir.mkdir(parents=True)
    exe = tmp_path / "build" / "A" / "A.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    with pytest.raises(PackagingError, match="缺少 Windows 图标"):
        inst._windows(tmp_path, s)


def test_windows_missing_executable_is_prechecked(tmp_path, no_iscc, monkeypatch):
    monkeypatch.setattr(inst, "platform", _FakePlatform("Windows", "AMD64"))
    s = _settings(tmp_path / "assets")
    s.asset_dir.mkdir(parents=True)
    (s.asset_dir / "logo.ico").write_bytes(b"ico")
    with pytest.raises(PackagingError, match="找不到 Windows 应用"):
        inst._windows(tmp_path, s)


def test_windows_all_resources_present_generates_iss(tmp_path, no_iscc, monkeypatch):
    """With both resources present the ISS is generated as before (regression)."""
    monkeypatch.setattr(inst, "platform", _FakePlatform("Windows", "AMD64"))
    s = _settings(tmp_path / "assets")
    s.asset_dir.mkdir(parents=True)
    (s.asset_dir / "logo.ico").write_bytes(b"ico")
    exe = tmp_path / "build" / "A" / "A.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    out = inst._windows(tmp_path, s)
    assert out.name == "A-V1.0_Windows.exe", out


# --- _linux ------------------------------------------------------------------

def test_linux_missing_icon_is_prechecked(tmp_path, monkeypatch):
    monkeypatch.setattr(inst, "platform", _FakePlatform("Linux"))
    monkeypatch.setattr(inst.shutil, "which", lambda name: "/usr/bin/dpkg-deb" if name == "dpkg-deb" else None)
    monkeypatch.setattr(inst, "installer_path", lambda root, s, system=None: root / "build" / "out.deb")
    s = _settings(tmp_path / "assets")
    s.asset_dir.mkdir(parents=True)
    exe = tmp_path / "build" / "A"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"#!/bin/sh\n")
    with pytest.raises(PackagingError, match="缺少 Linux 图标"):
        inst._linux(tmp_path, s)


def test_linux_all_resources_present(tmp_path, monkeypatch):
    monkeypatch.setattr(inst, "platform", _FakePlatform("Linux"))
    monkeypatch.setattr(inst.shutil, "which", lambda name: "/usr/bin/dpkg-deb" if name == "dpkg-deb" else None)
    monkeypatch.setattr(inst, "installer_path", lambda root, s, system=None: root / "build" / "out.deb")
    monkeypatch.setattr(inst, "_run", lambda cmd, root: type("R", (), {"returncode": 0})())
    s = _settings(tmp_path / "assets")
    s.asset_dir.mkdir(parents=True)
    (s.asset_dir / "logo.png").write_bytes(b"png")
    exe = tmp_path / "build" / "A"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"#!/bin/sh\n")
    inst._linux(tmp_path, s)   # must not raise
    assert (tmp_path / "build" / "cache" / "deb" / "a" / "DEBIAN").is_dir()