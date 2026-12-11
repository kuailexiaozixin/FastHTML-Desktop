"""0.2.55 — AppImage packaging (Tauri's Linux portable target parity).

Before 0.2.55 the Linux target emitted ONLY a .deb, so a user without the
Debian toolchain (Arch/Fedora users, Debian-less CI images) had no
distributable Linux artifact. Tauri's `bundle.targets` includes AppImage —
a self-mounting portable format needing no root and no dpkg.

0.2.55 adds the AppImage format, selected by `[packaging] linuxFormat` in
forge.toml ("deb" is the default, so every existing app is unchanged):

* the AppDir layout the spec requires — AppRun, <slug>.desktop,
  <slug>.png, usr/bin/<slug>, usr/share/applications/<slug>.desktop;
* the same single-line field discipline as _linux (0.2.2);
* appimagetool (AppImageKit) invoked the way Tauri invokes it, with an
  actionable message when it is missing;
* `verify_installer` accepts the ELF magic an AppImage carries, not only the
  deb `!<arch>` magic.

Each test is a mutation check: revert the 0.2.55 fix in pkg/installer.py or
settings.py and this file goes red.
"""
from __future__ import annotations

import os
import stat
import types
from pathlib import Path

import pytest

from fasthtml_desktop.pkg import installer
from fasthtml_desktop.pkg.installer import PackagingError
from fasthtml_desktop.settings import Settings, SettingsError


# --- fixtures ------------------------------------------------------------------

def _settings(tmp_path, monkeypatch, **kw):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="App"\nslug="app"\nversion="1.0.0"\n'
        'identifier="com.example.app"\ndeveloper="D"\ndescription="desc"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        + (f'[packaging]\nlinuxFormat = "{kw["fmt"]}"\n' if kw.get("fmt") else ""),
        encoding="utf-8",
    )
    return Settings.load(p)


def _make_app(settings, tmp_path):
    """A prebuilt payload + the required icon, as `forge build` would leave them."""
    exe = tmp_path / "build" / settings.project.name
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"#!/bin/sh\necho ok\n")
    exe.chmod(0o755)
    icon = settings.asset_dir / "logo.png"
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 32)
    return exe


@pytest.fixture(autouse=True)
def no_real_tool(monkeypatch):
    """Never invoke a real appimagetool in unit tests: record and fake it."""
    calls = []

    class _FakeTool:
        pass

    def _run(cmd, root):
        calls.append(list(cmd))
        # Write to the OUTPUT argument, identified by suffix — never by a fixed
        # index: cmd[2] is a flag for dpkg and cmd[-1] is the ARCHITECTURE for
        # appimagetool. Both wrong-index guesses littered the repository with
        # stray files (`--root-owner-group`, `x86_64`).
        target = next(
            (a for a in cmd if str(a).endswith((".AppImage", ".deb"))), None)
        if target:
            Path(target).write_bytes(b"\x7fELF" + b"\0" * 2000)
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(installer, "_run", _run)
    monkeypatch.setattr(installer, "_find_appimage_tool", lambda: Path("/usr/bin/appimagetool"))
    return calls


# --- the format selector ------------------------------------------------------

def test_default_format_is_deb(tmp_path, monkeypatch):
    """Absence of [packaging] keeps the deb behaviour (backward compatible)."""
    s = _settings(tmp_path, monkeypatch)
    assert s.packaging.linux_format == "deb"
    assert installer._linux_format(s) == "deb"
    assert installer.installer_path(tmp_path, s, "Linux").name == "App-V1.0.0_Linux.deb"


def test_appimage_format_selected(tmp_path, monkeypatch):
    s = _settings(tmp_path, monkeypatch, fmt="appimage")
    assert s.packaging.linux_format == "appimage"
    assert installer._linux_format(s) == "appimage"
    assert installer.installer_path(tmp_path, s, "Linux").name == "App-V1.0.0_Linux.AppImage"


def test_format_is_case_insensitive(tmp_path, monkeypatch):
    s = _settings(tmp_path, monkeypatch, fmt="APPIMAGE")
    assert installer._linux_format(s) == "appimage"


@pytest.mark.parametrize("bad", ["exe", "APP", "rpm5", "appimg"])
def test_unknown_format_rejected(tmp_path, monkeypatch, bad):
    # NOTE: "rpm" is no longer in this list — 0.2.56 made it a valid format.
    with pytest.raises(SettingsError, match="linuxFormat"):
        _settings(tmp_path, monkeypatch, fmt=bad)


def test_rpm_is_now_a_valid_format(tmp_path, monkeypatch):
    """0.2.56 added rpm; the format accept-list must include it."""
    s = _settings(tmp_path, monkeypatch, fmt="rpm")
    assert installer._linux_format(s) == "rpm"
    assert installer.installer_path(tmp_path, s, "Linux").name.endswith(".rpm")


def test_empty_format_string_rejected(tmp_path, monkeypatch):
    """An explicitly-empty value is not the same as an absent key."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="App"\nslug="app"\nversion="1.0.0"\n'
        'identifier="com.example.app"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[packaging]\nlinuxFormat = ""\n',
        encoding="utf-8",
    )
    with pytest.raises(SettingsError, match="linuxFormat"):
        Settings.load(p)


def test_format_key_in_the_known_registry(tmp_path, monkeypatch):
    import fasthtml_desktop.settings as st
    assert "linuxFormat" in st._KNOWN_TABLES["packaging"]


def test_unknown_key_in_packaging_rejected(tmp_path, monkeypatch):
    """0.2.31's unknown-key check must extend to the new [packaging] table."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="App"\nslug="app"\nversion="1.0.0"\n'
        'identifier="com.example.app"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[packaging]\nlinuxFormat = "deb"\nlinuxFormatt = "appimage"\n',
        encoding="utf-8",
    )
    with pytest.raises(SettingsError, match="linuxFormatt"):
        Settings.load(p)


# --- the AppDir layout -------------------------------------------------------

def test_appdir_layout_matches_the_spec(tmp_path, monkeypatch):
    """The AppImage spec's mandatory AppDir contents, all present."""
    s = _settings(tmp_path, monkeypatch, fmt="appimage")
    _make_app(s, tmp_path)
    out = installer._appimage(tmp_path, s)
    app_dir = tmp_path / "build" / "cache" / "appimage" / "AppDir-app"

    assert (app_dir / "AppRun").is_file(), "AppRun is the runtime's entry point"
    assert os.access(app_dir / "AppRun", os.X_OK), "AppRun MUST be executable"
    assert (app_dir / "app.desktop").is_file()
    assert (app_dir / "app.png").is_file()
    assert (app_dir / "usr" / "bin" / "app").is_file()
    assert (app_dir / "usr" / "share" / "applications" / "app.desktop").is_file()
    # AppRun must exec OUR slug, not a literal placeholder
    assert 'exec "$HERE/usr/bin/app" "$@"' in (app_dir / "AppRun").read_text(encoding="utf-8")
    # and the desktop entry names the app
    entry = (app_dir / "app.desktop").read_text(encoding="utf-8")
    assert "Name=App" in entry and "Exec=app" in entry and "Icon=app" in entry


def test_output_is_an_elf_appimage(tmp_path, monkeypatch):
    """The produced artifact is an executable AppImage (ELF magic)."""
    s = _settings(tmp_path, monkeypatch, fmt="appimage")
    _make_app(s, tmp_path)
    out = installer._appimage(tmp_path, s)
    assert out.read_bytes()[:4] == b"\x7fELF"
    assert os.access(out, os.X_OK), "an AppImage that cannot run is useless"
    assert out.name.endswith(".AppImage"), out.name


def test_verify_accepts_the_elf_header(tmp_path, monkeypatch):
    """`verify_installer` must not reject the AppImage's ELF magic as 'not a deb'."""
    s = _settings(tmp_path, monkeypatch, fmt="appimage")
    _make_app(s, tmp_path)
    out = installer._appimage(tmp_path, s)
    errors = installer.verify_installer(out, "Linux")
    assert errors == [], f"the AppImage must pass verification: {errors}"


def test_verify_still_rejects_garbage(tmp_path):
    """A non-ELF non-deb file still fails (no format is silently accepted)."""
    garbage = tmp_path / "garbage.AppImage"
    garbage.write_bytes(b"garbage" + b"\0" * 2048)
    errors = installer.verify_installer(garbage, "Linux")
    assert any("文件头无效" in e for e in errors), errors


def test_create_installer_dispatches_to_appimage(tmp_path, monkeypatch):
    s = _settings(tmp_path, monkeypatch, fmt="appimage")
    _make_app(s, tmp_path)
    monkeypatch.setattr(installer.platform, "system", lambda: "Linux")
    out = installer.create_installer(tmp_path, s)
    assert out.name.endswith(".AppImage")


def test_create_installer_deb_is_still_the_default(tmp_path, monkeypatch):
    """The pre-0.2.55 deb path is untouched when no format is configured."""
    s = _settings(tmp_path, monkeypatch)
    _make_app(s, tmp_path)
    monkeypatch.setattr(installer.platform, "system", lambda: "Linux")
    monkeypatch.setattr(installer.shutil, "which", lambda name: "/usr/bin/dpkg-deb")

    def _fake_deb_run(cmd, root):
        # identify the output by suffix (a fixed index would hit a flag)
        target = next((a for a in cmd if str(a).endswith(".deb")), None)
        if target:
            Path(target).write_bytes(b"!<arch>\n" + b"\0" * 2000)
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(installer, "_run", _fake_deb_run)
    out = installer.create_installer(tmp_path, s)
    assert out.name.endswith(".deb")
    assert out.read_bytes()[:8] == b"!<arch>\n"


def test_missing_payload_is_a_clear_error(tmp_path, monkeypatch):
    s = _settings(tmp_path, monkeypatch, fmt="appimage")
    (tmp_path / "build").mkdir()
    with pytest.raises(PackagingError, match="找不到 Linux 应用"):
        installer._appimage(tmp_path, s)


def test_missing_icon_is_a_clear_error(tmp_path, monkeypatch):
    s = _settings(tmp_path, monkeypatch, fmt="appimage")
    exe = tmp_path / "build" / s.project.name
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"#!/bin/sh\n")
    with pytest.raises(PackagingError, match="缺少 Linux 图标"):
        installer._appimage(tmp_path, s)


def test_missing_tool_is_an_actionable_error(tmp_path, monkeypatch):
    """No appimagetool → the message names the download AND the deb fallback."""
    s = _settings(tmp_path, monkeypatch, fmt="appimage")
    _make_app(s, tmp_path)
    monkeypatch.setattr(installer, "_find_appimage_tool", lambda: None)
    with pytest.raises(PackagingError) as exc:
        installer._appimage(tmp_path, s)
    assert "appimagetool" in str(exc.value)
    assert "deb" in str(exc.value)


def test_newline_in_fields_rejected(tmp_path, monkeypatch):
    """The 0.2.2 single-line discipline applies to AppImage too (line-parsed files)."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="App"\nslug="app"\nversion="1.0.0"\n'
        'identifier="com.example.app"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[packaging]\nlinuxFormat = "appimage"\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    _make_app(s, tmp_path)
    # a NEWLINE in description would inject a fake key line into the .desktop
    object.__setattr__(s.project, "description", "line1\nline2")
    with pytest.raises(PackagingError, match="单行"):
        installer._appimage(tmp_path, s)