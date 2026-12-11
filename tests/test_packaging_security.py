"""0.2.2 packaging/entry security tests — three real defects:

1. _windows Inno Setup script must escape & (Inno preprocessor escape char)
2. _linux control/.desktop files must reject newline in name/description/developer
3. create_entry(name=...) must reject path-traversal / control-char names

Each test is a mutation check: revert the 0.2.2 fix in pkg/installer.py or
desktop/entries.py and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.desktop import entries
from fasthtml_desktop.pkg.installer import PackagingError


def _settings(tmp_path, name="Demo", description="desc"):
    """Minimal Settings-like object for installer _windows/_linux (no TOML).

    asset_dir is ABSOLUTE, matching the real Settings: project_root is
    resolve()d, so Settings.asset_dir is always an absolute path.
    """
    class _Proj:
        pass
    p = _Proj()
    p.name = name
    p.version = "1.0.0"
    p.slug = name.lower().replace(" ", "_") or "demo"
    p.developer = "Dev"
    p.description = description
    p.website = "https://example.com"
    p.windows_app_id = "AAAA-BBBB"
    class _S:
        pass
    s = _S()
    s.project = p
    s.asset_dir = tmp_path / "assets"
    return s


class _FakePlatform:
    def __init__(self, name):
        self._name = name

    def system(self):
        return self._name


# --- 1. Inno Setup & escaping ------------------------------------------------

def test_windows_iss_escapes_ampersand(tmp_path, monkeypatch):
    """q() in _windows must escape & for the Inno Setup preprocessor."""
    import fasthtml_desktop.pkg.installer as inst

    captured = {}
    def _fake_run(command, root):
        # ISCC mode: [iscc, /Qp, iss_path]
        if len(command) >= 3 and command[1] == "/Qp":
            captured["iss"] = Path(command[2]).read_text(encoding="utf-8-sig")
        return type("R", (), {"returncode": 0})()
    monkeypatch.setattr(inst, "_run", _fake_run)
    monkeypatch.setattr(inst, "_find_iscc", lambda: Path("ISCC.exe"))
    monkeypatch.setattr(inst, "installer_path",
                        lambda root, s, system=None: root / "build" / "out.exe")

    root = tmp_path
    settings = _settings(tmp_path, "App & More")
    app_dir = root / "build" / "App & More"
    app_dir.mkdir(parents=True)
    (app_dir / "App & More.exe").write_bytes(b"MZ" + b"x" * 200)
    (root / "assets").mkdir()
    (root / "assets" / "logo.ico").write_bytes(b"ico")

    inst._windows(root, settings)
    assert "App &amp; More" in captured.get("iss", ""), \
        f"& not escaped in .iss: {captured.get('iss', '')[:200]}"


# --- 2. Linux control/.desktop newline rejection ------------------------------

def test_linux_rejects_newline_in_name(tmp_path, monkeypatch):
    """_linux must reject a name containing \\n (control file field breakage).
    The newline guard fires BEFORE the executable lookup, so no real file is needed."""
    import fasthtml_desktop.pkg.installer as inst
    settings = _settings(tmp_path, "Good")
    settings.project.name = "Bad\nName"
    monkeypatch.setattr(inst, "installer_path",
                        lambda root, s, system=None: root / "build" / "out.deb")
    with pytest.raises(PackagingError, match="单行|换行"):
        inst._linux(tmp_path, settings)


def test_linux_rejects_newline_in_description(tmp_path, monkeypatch):
    """_linux must reject a description containing \\n."""
    import fasthtml_desktop.pkg.installer as inst
    settings = _settings(tmp_path, "Good", "line1\nline2")
    build = tmp_path / "build"
    build.mkdir(parents=True, exist_ok=True)
    (build / "Good").write_bytes(b"#!/bin/sh\n")
    monkeypatch.setattr(inst, "installer_path",
                        lambda root, s, system=None: root / "build" / "out.deb")
    with pytest.raises(PackagingError, match="单行|换行"):
        inst._linux(tmp_path, settings)


# --- 3. create_entry name path-traversal guard --------------------------------

@pytest.mark.parametrize("bad_name", [
    "../evil", "..", "../../x", "a/../../b", "",
    "x\0y", "a\nb", "tab\there",
])
def test_create_entry_rejects_traversal_names(bad_name):
    """create_entry must reject names that could escape the entry directory."""
    with pytest.raises((ValueError, OSError), match="name|穿越|traversal|非法|invalid"):
        entries.create_entry(bad_name, "/usr/bin/app")


def test_create_entry_accepts_legal_name(tmp_path, monkeypatch):
    """Legal names keep working (regression guard against over-blocking)."""
    monkeypatch.setattr(entries, "platform", _FakePlatform("Linux"))
    monkeypatch.setattr(entries, "_linux_apps_dir", lambda: tmp_path)
    monkeypatch.setattr(entries, "_linux_icons_dir", lambda: tmp_path / "icons")
    p = entries.create_entry("My App", "/usr/bin/app")
    assert p.exists()
    assert p.name == "My App.desktop"
