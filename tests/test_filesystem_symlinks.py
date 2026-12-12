"""0.2.118 — filesystem symlink discipline: honest links, no copytree escape.

Three pinned behaviours:
  * copy of a tree carrying an OUTWARD symlink is REFUSED (copytree would
    otherwise copy outside content into the root);
  * list/stat report the link AS a link (isSymlink + raw linkTarget);
  * the watch snapshot records links via lstat, so RETARGETING a link is a
    detectable change.

Symlink creation needs privilege on Windows (Developer Mode) — tests skip
cleanly when the platform refuses to create one.
"""
from __future__ import annotations

import os

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import FilesystemPlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="SL"\nslug="slt"\nversion="1.0.0"\n'
        'identifier="com.x.slt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    s.app_data_dir.mkdir(parents=True, exist_ok=True)
    return s


@pytest.fixture
def app(settings):
    a = Application(settings, plugins=[FilesystemPlugin()])
    a.storage.initialize()
    return a


def _call(a, method, params=None):
    return a.bridge.call(method, params)


def _symlink_or_skip(target, link):
    try:
        os.symlink(target, link)
    except OSError as exc:
        pytest.skip(f"cannot create symlink on this host: {exc}")


# --- copy tree discipline --------------------------------------------------------------------------------

def test_copy_tree_with_outward_symlink_is_refused(app, settings, tmp_path):
    outside = tmp_path / "outside-secret.txt"
    outside.write_text("SECRET", encoding="utf-8")
    (settings.app_data_dir / "tree").mkdir()
    (settings.app_data_dir / "tree" / "ok.txt").write_text("ok", encoding="utf-8")
    _symlink_or_skip(str(outside), settings.app_data_dir / "tree" / "leak.txt")

    res = _call(app, "fs.copy", {"from": "tree", "to": "copy"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "leak" in res["error"]["message"], res["error"]
    assert not (settings.app_data_dir / "copy").exists(), "nothing may be copied"


def test_copy_tree_with_inward_symlink_copies_its_content(app, settings):
    (settings.app_data_dir / "tree").mkdir()
    (settings.app_data_dir / "tree" / "real.txt").write_text("real", encoding="utf-8")
    _symlink_or_skip("real.txt", settings.app_data_dir / "tree" / "alias.txt")

    res = _call(app, "fs.copy", {"from": "tree", "to": "copy"})
    assert res["ok"] and res["data"] == {"copied": True}, res
    assert (settings.app_data_dir / "copy" / "alias.txt").read_text(encoding="utf-8") == "real"


def test_move_of_a_tree_with_an_outward_link_is_allowed(app, settings, tmp_path):
    """Move renames (discloses nothing); the link stays inert under _resolve."""
    outside = tmp_path / "outside.txt"
    outside.write_text("x", encoding="utf-8")
    (settings.app_data_dir / "tree").mkdir()
    _symlink_or_skip(str(outside), settings.app_data_dir / "tree" / "link.txt")

    res = _call(app, "fs.move", {"from": "tree", "to": "moved"})
    assert res["ok"] and res["data"] == {"moved": True}, res
    # and reading through the moved link is still refused by confinement:
    read = _call(app, "fs.readText", {"path": "moved/link.txt"})
    assert read["ok"] is False and read["error"]["code"] == "INVALID_PARAMS", read


# --- list / stat honesty -----------------------------------------------------------------------------------

def test_list_annotates_symlinks_with_their_raw_target(app, settings):
    (settings.app_data_dir / "real.txt").write_text("x", encoding="utf-8")
    _symlink_or_skip("real.txt", settings.app_data_dir / "alias.txt")

    entries = {e["name"]: e for e in _call(app, "fs.list", {"path": "."})["data"]}
    assert entries["alias.txt"]["isSymlink"] is True, entries
    assert entries["alias.txt"]["linkTarget"] == "real.txt", entries
    assert entries["real.txt"]["isSymlink"] is False, entries
    assert entries["real.txt"]["linkTarget"] is None, entries


def test_stat_reports_the_link_itself(app, settings):
    (settings.app_data_dir / "real.txt").write_text("content", encoding="utf-8")
    _symlink_or_skip("real.txt", settings.app_data_dir / "alias.txt")

    data = _call(app, "fs.stat", {"path": "alias.txt"})["data"]
    assert data["isSymlink"] is True and data["linkTarget"] == "real.txt", data
    # type/size still describe the TARGET (what reads through it would see)
    assert data["isFile"] is True and data["size"] == len("content"), data

    plain = _call(app, "fs.stat", {"path": "real.txt"})["data"]
    assert plain["isSymlink"] is False and plain["linkTarget"] is None, plain


# --- watch snapshot: retargeting a link is a change --------------------------------------------------------

def test_snapshot_detects_link_retargeting(app, settings):
    plugin = app.plugins[0]
    root = settings.app_data_dir
    other = root / "other.txt"
    other.write_text("other", encoding="utf-8")
    first = root / "first.txt"
    first.write_text("first", encoding="utf-8")
    link = root / "link.txt"
    _symlink_or_skip("first.txt", link)

    snap1 = plugin._snapshot(root, recursive=False)
    assert snap1["link.txt"][3] == "first.txt", snap1

    link.unlink()
    _symlink_or_skip("other.txt", link)
    snap2 = plugin._snapshot(root, recursive=False)
    assert snap1 != snap2, "retargeting the link must register as a change"
    assert snap2["link.txt"][3] == "other.txt", snap2


def test_reading_through_an_outward_symlink_stays_refused(app, settings, tmp_path):
    """_resolve's existing confinement (the 0.2.76 rule) covers direct reads."""
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    _symlink_or_skip(str(outside), settings.app_data_dir / "escape.txt")

    res = _call(app, "fs.readText", {"path": "escape.txt"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
