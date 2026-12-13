"""0.2.146 — fs.copy of a FILE is atomic (no truncated destination on crash).

``fs.copy`` of a single file used ``shutil.copy2(src, dst)`` — a direct write to
the destination. A crash mid-copy left a TRUNCATED destination where the old
content was, exactly the shape 0.2.144/0.2.145 closed on the write surfaces.
This pins the same tmp + fsync + os.replace discipline (copy2 to the temp
sibling preserves metadata, then the atomic replace).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import FilesystemPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="FC"\nslug="fc"\nversion="1.0.0"\n'
        'identifier="com.x.fc"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def app(settings):
    return Application(settings, plugins=[FilesystemPlugin()])


def _call(a, method, params=None):
    return a.bridge.call(method, params)


def _residue(data_dir: Path) -> list:
    return [p.name for p in data_dir.iterdir() if p.name.endswith(".part")]


def test_copy_file_leaves_no_temp_residue(app, settings):
    data_dir = Path(settings.app_data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "src.txt").write_text("payload", encoding="utf-8")
    res = _call(app, "fs.copy",
                {"from": "src.txt", "to": "dst.txt", "overwrite": True})
    assert res["ok"] and res["data"] == {"copied": True}, res
    assert _residue(data_dir) == [], _residue(data_dir)
    assert (data_dir / "dst.txt").read_text(encoding="utf-8") == "payload"


def test_failed_replace_preserves_previous_destination(app, settings, monkeypatch):
    """A crash at the last step must not truncate the destination file."""
    import fasthtml_desktop.plugins.filesystem_plugin as fs_mod

    src = Path(settings.app_data_dir) / "src.txt"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text("NEW PAYLOAD", encoding="utf-8")
    dst = Path(settings.app_data_dir) / "dst.txt"
    dst.write_text("OLD DESTINATION", encoding="utf-8")

    def _boom(s, d):
        raise OSError("disk on fire")

    monkeypatch.setattr(fs_mod.os, "replace", _boom)
    res = _call(app, "fs.copy",
                {"from": "src.txt", "to": "dst.txt", "overwrite": True})
    assert res["ok"] is False, res
    assert dst.read_text(encoding="utf-8") == "OLD DESTINATION", dst.read_text(
        encoding="utf-8")
    assert _residue(Path(settings.app_data_dir)) == [], "temp must be cleaned"


def test_copy_file_preserves_source_bytes(app, settings):
    src = Path(settings.app_data_dir) / "bin.dat"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(b"\x00\xff binary")
    _call(app, "fs.copy", {"from": "bin.dat", "to": "out.dat"})
    assert (Path(settings.app_data_dir) / "out.dat").read_bytes() == b"\x00\xff binary"
