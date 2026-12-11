"""0.2.56 — rpm packaging (Tauri's Linux native target parity).

0.2.55 added AppImage; an RPM is the remaining Linux format Tauri emits, and the
one Fedora/RHEL users' package manager expects. Without it a Fedora developer
can distribute an AppImage but not a real distro package.

`_rpm()` builds through `rpmbuild`, reusing the staging discipline:

* the whole build lives in ``build/cache/rpm`` via ``--define "_topdir"``, so
  nothing lands in the user's home RPM tree;
* the payload is staged into ``%_sourcedir`` (the only path ``%install`` can
  see) and the desktop entry is written by a heredoc — a real spec, not a
  pretend one;
* the same single-line field discipline as ``_linux`` (0.2.2);
* ``verify_installer`` accepts the RPM magic along with deb/ELF.

Each test is a mutation check: revert the 0.2.56 fix in pkg/installer.py or
settings.py and this file goes red.
"""
from __future__ import annotations

import os
import types
from pathlib import Path

import pytest

from fasthtml_desktop.pkg import installer
from fasthtml_desktop.pkg.installer import PackagingError
from fasthtml_desktop.settings import Settings, SettingsError

RPM_MAGIC = b"\xed\xab\xee\xdb"


@pytest.fixture
def no_real_tools(monkeypatch):
    """Never invoke real rpmbuild: record the call and produce a plausible RPM."""
    calls = {}

    def _run(cmd, root):
        calls.setdefault("cmds", []).append(list(cmd))
        if "rpmbuild" in str(cmd[0]):
            arch = cmd[-1] if cmd[-1] in ("aarch64", "x86_64") else "x86_64"
            out_dir = None
            # find the _topdir define, then drop the artifact under RPMS/<arch>
            for i, a in enumerate(cmd):
                if a == "--define" and i + 1 < len(cmd) and str(cmd[i + 1]).startswith("_topdir"):
                    out_dir = Path(str(cmd[i + 1]).split(" ", 1)[1]) / "RPMS" / arch
            if out_dir is None:
                raise AssertionError("the fake cannot locate _topdir")
            out_dir.mkdir(parents=True, exist_ok=True)
            slug = Path(cmd[-1]).stem if cmd[-1].endswith(".spec") else "app"
            # the spec path is the last arg for -bb <spec>
            spec = Path([a for a in cmd if str(a).endswith(".spec")][0])
            name = spec.stem
            version = "1.0.0"
            (out_dir / f"{name}-{version}-1.{arch}.rpm").write_bytes(RPM_MAGIC + b"\0" * 2000)
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(installer, "_run", _run)
    monkeypatch.setattr(installer.shutil, "which", lambda n: "/usr/bin/rpmbuild" if n == "rpmbuild" else None)
    return calls


def _settings(tmp_path, monkeypatch, fmt):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="App"\nslug="app"\nversion="1.0.0"\n'
        'identifier="com.example.app"\ndeveloper="D"\ndescription="desc"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        f'[packaging]\nlinuxFormat = "{fmt}"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def _make_app(s, tmp_path):
    exe = tmp_path / "build" / s.project.name
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"#!/bin/sh\necho ok\n")
    exe.chmod(0o755)
    icon = s.asset_dir / "logo.png"
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 32)


# --- the format selector -----------------------------------------------------

def test_rpm_format_selected(tmp_path, monkeypatch):
    s = _settings(tmp_path, monkeypatch, "rpm")
    assert s.packaging.linux_format == "rpm"
    assert installer._linux_format(s) == "rpm"
    assert installer.installer_path(tmp_path, s, "Linux").name == "App-V1.0.0_Linux.rpm"


def test_three_formats_have_distinct_suffixes(tmp_path, monkeypatch):
    for fmt, suffix in (("deb", ".deb"), ("appimage", ".AppImage"), ("rpm", ".rpm")):
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
        s = _settings(tmp_path, monkeypatch, fmt)
        assert installer.installer_path(tmp_path, s, "Linux").name.endswith(suffix), fmt


def test_unknown_format_still_rejected(tmp_path, monkeypatch):
    with pytest.raises(SettingsError, match="linuxFormat"):
        _settings(tmp_path, monkeypatch, "rpm5")


# --- the spec ------------------------------------------------------------------

def test_spec_is_a_real_rpm_spec(tmp_path, monkeypatch, no_real_tools):
    s = _settings(tmp_path, monkeypatch, "rpm")
    _make_app(s, tmp_path)
    out = installer._rpm(tmp_path, s)

    topdir = tmp_path / "build" / "cache" / "rpm"
    spec = (topdir / "SPECS" / "app.spec").read_text(encoding="utf-8")
    # every mandatory spec tag
    for field in ("Name:", "Version:", "Release:", "Summary:", "License:", "BuildArch:"):
        assert field in spec, field
    # the payload path conventions
    assert "/opt/app/bin/app" in spec, spec
    assert "%{_sourcedir}/App" in spec, spec
    # the desktop entry written by heredoc
    assert "[Desktop Entry]" in spec, spec
    assert "Exec=/opt/app/bin/app" in spec, spec
    # the %files manifest names what %install staged
    assert "/usr/share/applications/app.desktop" in spec, spec
    # rpmbuild was invoked with the isolated topdir, not the user's home tree
    cmd = no_real_tools["cmds"][0]
    assert cmd[0].endswith("rpmbuild"), cmd
    assert "--define" in cmd and any("_topdir" in a for a in cmd), cmd


def test_output_is_an_rpm_with_magic(tmp_path, monkeypatch, no_real_tools):
    s = _settings(tmp_path, monkeypatch, "rpm")
    _make_app(s, tmp_path)
    out = installer._rpm(tmp_path, s)
    assert out.name.endswith(".rpm")
    assert out.read_bytes()[:4] == RPM_MAGIC
    # the whole build stayed inside the project's build/cache
    assert out.parent == tmp_path / "build"


def test_payload_staged_in_sourcedir(tmp_path, monkeypatch, no_real_tools):
    """The payload must be staged where %install can actually see it."""
    s = _settings(tmp_path, monkeypatch, "rpm")
    _make_app(s, tmp_path)
    installer._rpm(tmp_path, s)
    topdir = tmp_path / "build" / "cache" / "rpm"
    assert (topdir / "SOURCES" / "App").is_file()
    assert (topdir / "SOURCES" / "logo.png").is_file()


def test_verify_accepts_the_rpm_magic(tmp_path, monkeypatch, no_real_tools):
    s = _settings(tmp_path, monkeypatch, "rpm")
    _make_app(s, tmp_path)
    out = installer._rpm(tmp_path, s)
    assert installer.verify_installer(out, "Linux") == []


def test_verify_still_rejects_non_packages(tmp_path):
    garbage = tmp_path / "garbage.rpm"
    garbage.write_bytes(b"garbage" + b"\0" * 2048)
    errors = installer.verify_installer(garbage, "Linux")
    assert any("文件头无效" in e for e in errors), errors


def test_create_installer_dispatches_to_rpm(tmp_path, monkeypatch, no_real_tools):
    s = _settings(tmp_path, monkeypatch, "rpm")
    _make_app(s, tmp_path)
    monkeypatch.setattr(installer.platform, "system", lambda: "Linux")
    out = installer.create_installer(tmp_path, s)
    assert out.name.endswith(".rpm")


def test_missing_payload_is_a_clear_error(tmp_path, monkeypatch, no_real_tools):
    s = _settings(tmp_path, monkeypatch, "rpm")
    (tmp_path / "build").mkdir()
    with pytest.raises(PackagingError, match="找不到 Linux 应用"):
        installer._rpm(tmp_path, s)


def test_missing_icon_is_a_clear_error(tmp_path, monkeypatch, no_real_tools):
    s = _settings(tmp_path, monkeypatch, "rpm")
    exe = tmp_path / "build" / s.project.name
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"#!/bin/sh\n")
    with pytest.raises(PackagingError, match="缺少 Linux 图标"):
        installer._rpm(tmp_path, s)


def test_missing_rpmbuild_is_an_actionable_error(tmp_path, monkeypatch):
    """No rpmbuild → the message names the package AND the other two formats."""
    s = _settings(tmp_path, monkeypatch, "rpm")
    _make_app(s, tmp_path)
    monkeypatch.setattr(installer.shutil, "which", lambda n: None)
    with pytest.raises(PackagingError) as exc:
        installer._rpm(tmp_path, s)
    assert "rpmbuild" in str(exc.value)
    assert "rpm-build" in str(exc.value)
    # every fallback is named
    assert "deb" in str(exc.value) and "appimage" in str(exc.value), exc.value


def test_newline_in_fields_rejected(tmp_path, monkeypatch, no_real_tools):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    s = _settings(tmp_path, monkeypatch, "rpm")
    _make_app(s, tmp_path)
    object.__setattr__(s.project, "description", "line1\nline2")
    with pytest.raises(PackagingError, match="单行"):
        installer._rpm(tmp_path, s)


def test_missing_rpmbuild_artifact_is_a_clear_error(tmp_path, monkeypatch, no_real_tools):
    """rpmbuild ran but produced nothing → say so instead of copying a ghost."""
    s = _settings(tmp_path, monkeypatch, "rpm")
    _make_app(s, tmp_path)
    monkeypatch.setattr(installer, "_run", lambda cmd, root: types.SimpleNamespace(returncode=0))
    with pytest.raises(PackagingError, match="未产出"):
        installer._rpm(tmp_path, s)