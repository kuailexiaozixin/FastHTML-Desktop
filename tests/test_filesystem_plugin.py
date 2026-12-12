"""0.2.76 — the ninth official plugin: scoped filesystem access (fs).

Before 0.2.76 the app's JavaScript had no file capability beyond the core
`storage` key-value JSON — Tauri ships tauri-plugin-fs for real files.

FilesystemPlugin (namespace `fs`) is stdlib-only and root-confined:
  * default root = the app data directory; explicit roots= REPLACES it
    (allowlist stance);
  * confinement BEFORE any I/O (traversal/absolute-outside refused);
  * 16 MiB caps on reads and writes;
  * non-empty dir removal requires recursive=true;
  * missing paths are NOT_FOUND, malformed inputs INVALID_PARAMS.

Boundary with core `storage`: storage is a tiny JSON blob; fs is real files,
confined. The two never overlap.

Each test is a mutation check: revert the 0.2.76 change and this file goes red.
All tests run in tmp dirs — the real filesystem outside tmp is never touched.
"""
from __future__ import annotations

import base64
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


# --- happy paths -------------------------------------------------------------------

def test_write_read_text_round_trip(app):
    w = _call(app, "fs.writeText", {"path": "notes/hello.txt", "text": "你好，文件"})
    assert w["ok"] and w["data"]["written"] == len("你好，文件".encode("utf-8")), w
    r = _call(app, "fs.readText", {"path": "notes/hello.txt"})
    assert r["data"] == {"text": "你好，文件"}, r


def test_write_read_bytes_round_trip(app):
    payload = b"\x00\xff\xfe binary"
    w = _call(app, "fs.writeFile",
              {"path": "blob.bin", "dataB64": base64.b64encode(payload).decode()})
    assert w["ok"], w
    r = _call(app, "fs.readFile", {"path": "blob.bin"})
    assert base64.b64decode(r["data"]["dataB64"]) == payload, r


def test_list_shows_files_and_dirs(app):
    _call(app, "fs.writeText", {"path": "d/a.txt", "text": "a"})
    _call(app, "fs.mkdir", {"path": "d/sub"})
    res = _call(app, "fs.list", {"path": "d"})
    names = {e["name"]: e for e in res["data"]}
    assert names["a.txt"]["isDir"] is False and names["a.txt"]["size"] == 1, res
    assert names["sub"]["isDir"] is True, res


def test_exists_and_stat(app):
    assert _call(app, "fs.exists", {"path": "gone.txt"})["data"] is False
    _call(app, "fs.writeText", {"path": "here.txt", "text": "12345"})
    assert _call(app, "fs.exists", {"path": "here.txt"})["data"] is True
    st = _call(app, "fs.stat", {"path": "here.txt"})["data"]
    assert st["isFile"] is True and st["isDir"] is False and st["size"] == 5, st
    assert st["modifiedMs"] > 0


def test_mkdir_and_remove(app):
    assert _call(app, "fs.mkdir", {"path": "a/b/c"})["data"] == {"created": True}
    assert _call(app, "fs.mkdir", {"path": "a/b/c"})["data"] == {"created": False}
    assert _call(app, "fs.remove", {"path": "a"})["ok"] is False   # non-empty, no recursive
    assert _call(app, "fs.remove", {"path": "a", "recursive": True})["data"] == {"removed": True}
    assert _call(app, "fs.exists", {"path": "a"})["data"] is False
    assert _call(app, "fs.remove", {"path": "a"})["data"] == {"removed": False}


def test_remove_single_file(app):
    _call(app, "fs.writeText", {"path": "one.txt", "text": "x"})
    assert _call(app, "fs.remove", {"path": "one.txt"})["data"] == {"removed": True}


def test_default_root_is_the_data_dir(app, settings):
    cap = _call(app, "fs.capability")
    assert cap["data"]["available"] is True
    assert cap["data"]["roots"] == [str(settings.app_data_dir.resolve())], cap


def test_absolute_path_inside_the_root_is_accepted(app, settings):
    inside = settings.app_data_dir / "abs.txt"
    _call(app, "fs.writeText", {"path": str(inside), "text": "abs"})
    assert inside.read_text(encoding="utf-8") == "abs"


def test_explicit_roots_replace_the_default(settings, tmp_path):
    """roots=[...] REPLACES the data dir (allowlist stance, Tauri-style)."""
    custom = tmp_path / "custom-root"
    custom.mkdir()
    app2 = Application(settings, plugins=[FilesystemPlugin(roots=[custom])])
    assert _call(app2, "fs.capability")["data"]["roots"] == [str(custom.resolve())]
    # the data dir is no longer reachable
    res = _call(app2, "fs.writeText", {"path": "sneak.txt", "text": "x"})
    assert res["ok"] is True   # relative resolves against the FIRST (custom) root
    assert (custom / "sneak.txt").is_file()
    assert not (settings.app_data_dir / "sneak.txt").exists()


# --- confinement -----------------------------------------------------------------

def test_traversal_is_refused(app, settings):
    for evil in ("../escape.txt", "a/../../escape.txt", "..\\escape.txt"):
        res = _call(app, "fs.writeText", {"path": evil, "text": "x"})
        assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (evil, res)
        assert "超出" in res["error"]["message"], res["error"]


def test_absolute_outside_is_refused(app, tmp_path):
    outside = tmp_path.parent / "outside-fs-test.txt"
    res = _call(app, "fs.writeText", {"path": str(outside), "text": "x"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert not outside.exists()


def test_read_outside_is_refused(app, tmp_path):
    secret = tmp_path.parent / "secret-fs.txt"
    secret.write_text("secret", encoding="utf-8")
    res = _call(app, "fs.readText", {"path": str(secret)})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


# --- missing / malformed ---------------------------------------------------------

def test_missing_path_is_not_found(app):
    res = _call(app, "fs.readText", {"path": "nope.txt"})
    assert res["ok"] is False and res["error"]["code"] == "NOT_FOUND", res
    res2 = _call(app, "fs.stat", {"path": "nope.txt"})
    assert res2["error"]["code"] == "NOT_FOUND", res2


@pytest.mark.parametrize("bad", [None, "", "   ", 42])
def test_bad_path_is_invalid_params(app, bad):
    res = _call(app, "fs.readText", {"path": bad})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "path" in res["error"]["message"], res["error"]


def test_list_on_a_file_is_invalid_params(app):
    _call(app, "fs.writeText", {"path": "f.txt", "text": "x"})
    res = _call(app, "fs.list", {"path": "f.txt"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_bad_base64_is_invalid_params(app):
    res = _call(app, "fs.writeFile", {"path": "x.bin", "dataB64": "!!! nope !!!"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "base64" in res["error"]["message"], res["error"]


def test_non_string_text_is_invalid_params(app):
    res = _call(app, "fs.writeText", {"path": "x.txt", "text": 42})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


# --- size caps ---------------------------------------------------------------------

def test_oversized_write_is_refused(app):
    big = "a" * (16 * 1024 * 1024 + 1)
    res = _call(app, "fs.writeText", {"path": "big.txt", "text": big})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "过大" in res["error"]["message"], res["error"]


def test_oversized_read_is_refused(app, settings):
    big = settings.app_data_dir / "big.bin"
    big.parent.mkdir(parents=True, exist_ok=True)
    big.write_bytes(b"x" * (16 * 1024 * 1024 + 1))
    res = _call(app, "fs.readFile", {"path": "big.bin"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


# --- copy / move (0.2.85) -------------------------------------------------------------

def test_copy_file_round_trip(app, settings):
    _call(app, "fs.writeText", {"path": "src.txt", "text": "payload"})
    res = _call(app, "fs.copy", {"from": "src.txt", "to": "deep/dst.txt"})
    assert res["data"] == {"copied": True}, res
    # source survives, destination has the content (parents auto-created)
    assert (settings.app_data_dir / "src.txt").is_file()
    assert (settings.app_data_dir / "deep" / "dst.txt").read_text(encoding="utf-8") == "payload"


def test_copy_binary_file(app, settings):
    payload = b"\x00\x01\x02binary"
    _call(app, "fs.writeFile",
          {"path": "b.bin", "dataB64": base64.b64encode(payload).decode()})
    assert _call(app, "fs.copy", {"from": "b.bin", "to": "b2.bin"})["ok"] is True
    assert (settings.app_data_dir / "b2.bin").read_bytes() == payload


def test_copy_directory_tree(app, settings):
    _call(app, "fs.writeText", {"path": "tree/sub/inner.txt", "text": "inner"})
    res = _call(app, "fs.copy", {"from": "tree", "to": "tree-copy"})
    assert res["data"] == {"copied": True}, res
    assert (settings.app_data_dir / "tree-copy" / "sub" / "inner.txt").read_text(
        encoding="utf-8") == "inner"


def test_copy_directory_onto_existing_is_refused(app, settings):
    _call(app, "fs.writeText", {"path": "tree/a.txt", "text": "a"})
    _call(app, "fs.mkdir", {"path": "tree-copy"})
    res = _call(app, "fs.copy", {"from": "tree", "to": "tree-copy"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "已存在" in res["error"]["message"], res["error"]


def test_move_file(app, settings):
    _call(app, "fs.writeText", {"path": "orig.txt", "text": "move me"})
    res = _call(app, "fs.move", {"from": "orig.txt", "to": "moved.txt"})
    assert res["data"] == {"moved": True}, res
    assert not (settings.app_data_dir / "orig.txt").exists()
    assert (settings.app_data_dir / "moved.txt").read_text(encoding="utf-8") == "move me"


def test_move_directory(app, settings):
    _call(app, "fs.writeText", {"path": "d1/f.txt", "text": "f"})
    assert _call(app, "fs.move", {"from": "d1", "to": "d2"})["data"] == {"moved": True}
    assert (settings.app_data_dir / "d2" / "f.txt").is_file()
    assert not (settings.app_data_dir / "d1").exists()


def test_move_onto_existing_is_refused_and_preserves_both(app, settings):
    _call(app, "fs.writeText", {"path": "a.txt", "text": "A"})
    _call(app, "fs.writeText", {"path": "b.txt", "text": "B"})
    res = _call(app, "fs.move", {"from": "a.txt", "to": "b.txt"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert (settings.app_data_dir / "a.txt").read_text(encoding="utf-8") == "A"
    assert (settings.app_data_dir / "b.txt").read_text(encoding="utf-8") == "B"


def test_copy_move_same_path_is_refused(app):
    _call(app, "fs.writeText", {"path": "same.txt", "text": "x"})
    for method in ("fs.copy", "fs.move"):
        res = _call(app, method, {"from": "same.txt", "to": "same.txt"})
        assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", (method, res)


def test_copy_move_missing_source_is_not_found(app):
    for method in ("fs.copy", "fs.move"):
        res = _call(app, method, {"from": "ghost.txt", "to": "dst.txt"})
        assert res["ok"] is False and res["error"]["code"] == "NOT_FOUND", (method, res)


def test_copy_destination_outside_root_is_refused(app, settings, tmp_path):
    _call(app, "fs.writeText", {"path": "src.txt", "text": "x"})
    outside = tmp_path.parent / "escaped-copy.txt"
    res = _call(app, "fs.copy", {"from": "src.txt", "to": str(outside)})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert not outside.exists(), "nothing may be created outside the root"


def test_move_destination_traversal_is_refused(app):
    _call(app, "fs.writeText", {"path": "src.txt", "text": "x"})
    res = _call(app, "fs.move", {"from": "src.txt", "to": "../escaped.txt"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_copy_file_onto_a_directory_is_refused(app):
    _call(app, "fs.writeText", {"path": "f.txt", "text": "x"})
    _call(app, "fs.mkdir", {"path": "adir"})
    res = _call(app, "fs.copy", {"from": "f.txt", "to": "adir"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


# --- copy overwrite (0.2.90): explicit, never silent --------------------------------

def test_copy_onto_existing_file_without_overwrite_is_refused(app, settings):
    """0.2.90 tightened this: the pre-0.2.90 silent copy2 overwrite is gone."""
    _call(app, "fs.writeText", {"path": "dst.txt", "text": "ORIGINAL"})
    _call(app, "fs.writeText", {"path": "src.txt", "text": "NEW"})
    res = _call(app, "fs.copy", {"from": "src.txt", "to": "dst.txt"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "overwrite=true" in res["error"]["message"], res["error"]
    assert (settings.app_data_dir / "dst.txt").read_text(encoding="utf-8") == "ORIGINAL"


def test_copy_with_overwrite_true_replaces_the_file(app, settings):
    _call(app, "fs.writeText", {"path": "dst.txt", "text": "ORIGINAL"})
    _call(app, "fs.writeText", {"path": "src.txt", "text": "NEW"})
    res = _call(app, "fs.copy", {"from": "src.txt", "to": "dst.txt", "overwrite": True})
    assert res["data"] == {"copied": True}, res
    assert (settings.app_data_dir / "dst.txt").read_text(encoding="utf-8") == "NEW"


def test_copy_overwrite_bad_type_is_invalid_params(app):
    _call(app, "fs.writeText", {"path": "s.txt", "text": "x"})
    res = _call(app, "fs.copy", {"from": "s.txt", "to": "d.txt", "overwrite": "yes"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "overwrite" in res["error"]["message"], res["error"]


def test_copy_dir_with_overwrite_merges(app, settings):
    """overwrite=true on dirs = merge: same-name files replaced, others kept."""
    _call(app, "fs.writeText", {"path": "src-tree/shared.txt", "text": "NEW"})
    _call(app, "fs.writeText", {"path": "src-tree/only-src.txt", "text": "S"})
    _call(app, "fs.writeText", {"path": "dst-tree/shared.txt", "text": "OLD"})
    _call(app, "fs.writeText", {"path": "dst-tree/only-dst.txt", "text": "D"})
    res = _call(app, "fs.copy",
                {"from": "src-tree", "to": "dst-tree", "overwrite": True})
    assert res["data"] == {"copied": True}, res
    root = settings.app_data_dir / "dst-tree"
    assert (root / "shared.txt").read_text(encoding="utf-8") == "NEW"
    assert (root / "only-src.txt").read_text(encoding="utf-8") == "S"
    assert (root / "only-dst.txt").read_text(encoding="utf-8") == "D"


def test_copy_dir_onto_existing_file_refused_even_with_overwrite(app):
    _call(app, "fs.writeText", {"path": "d/f.txt", "text": "x"})
    _call(app, "fs.writeText", {"path": "afile.txt", "text": "y"})
    res = _call(app, "fs.copy",
                {"from": "d", "to": "afile.txt", "overwrite": True})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res


def test_move_with_overwrite_true_is_refused_explicitly(app):
    """move never overwrites — overwrite=true is refused, not silently ignored."""
    _call(app, "fs.writeText", {"path": "a.txt", "text": "A"})
    _call(app, "fs.writeText", {"path": "b.txt", "text": "B"})
    res = _call(app, "fs.move", {"from": "a.txt", "to": "b.txt", "overwrite": True})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "不支持覆盖" in res["error"]["message"], res["error"]


# --- gating --------------------------------------------------------------------------

def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[FilesystemPlugin()], core_api=[])
    res = app.bridge.call("fs.list", {"path": "."})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings):
    app = Application(settings, plugins=[FilesystemPlugin()], core_api=["fs"])
    assert app.bridge.call("fs.capability")["ok"] is True


def test_per_window_narrowing_hides_the_plugin(settings):
    app = Application(settings, plugins=[FilesystemPlugin()])
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("fs.capability", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("fs.capability", window="main")["ok"] is True


def test_plugin_exposes_all_commands(settings):
    app = Application(settings, plugins=[FilesystemPlugin()])
    assert "fs" in app.plugin_names
    assert {
        "fs.capability", "fs.list", "fs.readText", "fs.readFile", "fs.writeText",
        "fs.writeFile", "fs.exists", "fs.mkdir", "fs.remove", "fs.copy",
        "fs.move", "fs.stat",
    } <= set(app.bridge.methods)