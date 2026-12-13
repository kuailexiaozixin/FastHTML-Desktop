"""0.2.144 — fs writes are atomic (no truncated files on crash).

``fs.writeText``/``fs.writeFile`` wrote straight to the target path. A crash
mid-write (process kill, disk full at the wrong moment) left a TRUNCATED file
where the old content used to be — the exact data-loss shape the core storage
layer already refuses (json_store writes tmp + fsync + os.replace). This pins
the same discipline on the fs surface:

  * a write leaves no ``.part``/temp sibling behind;
  * a failure at the LAST step (replace) preserves the previous content and
    cleans the temp file (monkeypatched os.replace raising is the crash probe).
"""
from __future__ import annotations

import base64
import os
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
        '[project]\nname="FS"\nslug="fst"\nversion="1.0.0"\n'
        'identifier="com.x.fst"\ndeveloper="D"\nformat=6\n'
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
    return [p.name for p in data_dir.iterdir()
            if p.name.endswith(".part") or ".tmp" in p.name]


def test_write_text_leaves_no_temp_residue(app, settings):
    _call(app, "fs.writeText", {"path": "a.txt", "text": "hello"})
    data_dir = Path(settings.app_data_dir)
    assert _residue(data_dir) == [], _residue(data_dir)
    assert (data_dir / "a.txt").read_text(encoding="utf-8") == "hello"


def test_write_file_leaves_no_temp_residue(app, settings):
    payload = b"\x00\xff binary"
    _call(app, "fs.writeFile",
          {"path": "b.bin", "dataB64": base64.b64encode(payload).decode()})
    data_dir = Path(settings.app_data_dir)
    assert _residue(data_dir) == [], _residue(data_dir)
    assert (data_dir / "b.bin").read_bytes() == payload


def test_failed_replace_preserves_previous_content(app, settings, monkeypatch):
    """A crash at the last step must not truncate the target file."""
    import fasthtml_desktop.plugins.filesystem_plugin as fs_mod

    target = Path(settings.app_data_dir) / "keep.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("OLD CONTENT", encoding="utf-8")

    def _boom(src, dst):
        raise OSError("disk on fire")

    monkeypatch.setattr(fs_mod.os, "replace", _boom)
    res = _call(app, "fs.writeText", {"path": "keep.txt", "text": "NEW"})
    assert res["ok"] is False, res
    assert target.read_text(encoding="utf-8") == "OLD CONTENT", target.read_text(
        encoding="utf-8")
    assert _residue(Path(settings.app_data_dir)) == [], "temp must be cleaned"


def test_failed_replace_cleans_temp_on_bytes_write(app, settings, monkeypatch):
    import fasthtml_desktop.plugins.filesystem_plugin as fs_mod

    target = Path(settings.app_data_dir) / "keep.bin"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"OLD")
    monkeypatch.setattr(fs_mod.os, "replace", lambda s, d: (_ for _ in ()).throw(
        OSError("nope")))
    res = _call(app, "fs.writeFile",
                 {"path": "keep.bin", "dataB64": base64.b64encode(b"NEW").decode()})
    assert res["ok"] is False, res
    assert target.read_bytes() == b"OLD"
    assert _residue(Path(settings.app_data_dir)) == []
