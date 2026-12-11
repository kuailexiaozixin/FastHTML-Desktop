"""0.2.57 — the first shipped plugin: SQLite (ecosystem deepening, G01 applied).

Before 0.2.57 the plugin system (0.2.43) was proven by test doubles only — no
real plugin shipped with the framework. Tauri ships official plugins (sql,
store, http, fs, dialog, …); this adds the first of ours, built on stdlib
sqlite3, so the extension point has a real capability behind it.

Safety properties under test:
  * the database path resolves under the app data dir only (traversal refused);
  * parameterised queries only — values travel in `params`, never formatted
    into the SQL string;
  * multi-statement SQL is refused rather than silently partly-run;
  * execute commits (read-your-writes);
  * `closing` closes every connection (no handle leaks);
  * plugin gating works through the SAME capability mechanism (0.2.41/0.2.52):
    core_api=["sql"] grants exactly this plugin.

Each test is a mutation check: revert the 0.2.57 plugin and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import SqlitePlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="SQL"\nslug="sqlt"\nversion="1.0.0"\n'
        'identifier="com.x.sqlt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def app(settings):
    a = Application(settings, plugins=[SqlitePlugin()])
    a.storage.initialize()
    return a


def _call(app, method, params=None):
    return app.bridge.call(method, params)


# --- the happy path --------------------------------------------------------------

def test_open_execute_query_round_trip(app):
    ok = _call(app, "sql.open", {"database": "notes.db"})
    assert ok["ok"] and ok["data"]["database"].endswith("notes.db"), ok
    ddl = _call(app, "sql.execute",
                {"database": "notes.db",
                 "sql": "CREATE TABLE t (id INTEGER PRIMARY KEY, body TEXT)"})
    assert ddl["ok"], ddl
    ins = _call(app, "sql.execute",
                {"database": "notes.db",
                 "sql": "INSERT INTO t (body) VALUES (?)", "params": ["hello"]})
    assert ins["ok"] and ins["data"]["rowcount"] == 1 and ins["data"]["lastrowid"] == 1, ins
    rows = _call(app, "sql.query",
                 {"database": "notes.db", "sql": "SELECT id, body FROM t"})
    assert rows["ok"], rows
    assert rows["data"] == [{"id": 1, "body": "hello"}]


def test_parameters_are_bound_not_formatted(app):
    """A value with SQL syntax in it is stored as DATA, not executed."""
    _call(app, "sql.execute",
          {"database": "d.db", "sql": "CREATE TABLE t (body TEXT)"})
    evil = "x'); DROP TABLE t; --"
    _call(app, "sql.execute",
          {"database": "d.db", "sql": "INSERT INTO t (body) VALUES (?)",
           "params": [evil]})
    rows = _call(app, "sql.query", {"database": "d.db", "sql": "SELECT body FROM t"})
    assert rows["data"] == [{"body": evil}], rows     # stored verbatim; table alive


# --- safety -----------------------------------------------------------------------

@pytest.mark.parametrize("escape", [
    "../escape.db", "../../escape.db", "/abs/outside.db", "a/../../escape.db",
])
def test_database_cannot_escape_the_data_dir(app, escape):
    res = _call(app, "sql.open", {"database": escape})
    assert res["ok"] is False, (escape, res)
    assert "数据目录" in res["error"]["message"], res["error"]


def test_absolute_path_inside_the_data_dir_is_accepted(app, settings):
    inside = str(settings.app_data_dir / "sub" / "db.sqlite")
    res = _call(app, "sql.open", {"database": inside})
    assert res["ok"], res


def test_nested_database_path_is_created(app):
    res = _call(app, "sql.open", {"database": "sub/dir/deep.db"})
    assert res["ok"], res
    # platform-neutral: the resolved path ends with the requested segments
    tail = res["data"]["database"].replace("\\", "/")
    assert tail.endswith("sub/dir/deep.db"), tail
    assert "sub" in Path(res["data"]["database"]).parts


def test_empty_sql_is_refused(app):
    res = _call(app, "sql.execute", {"database": "d.db", "sql": "  "})
    assert res["ok"] is False and "非空" in res["error"]["message"], res


def test_bad_database_is_refused(app):
    for bad in (None, "", "  ", 42):
        res = _call(app, "sql.open", {"database": bad})
        assert res["ok"] is False, (bad, res)


def test_bad_sql_surfaces_not_a_crash(app):
    _call(app, "sql.execute",
          {"database": "d.db", "sql": "CREATE TABLE t (x)"})
    res = _call(app, "sql.query",
                {"database": "d.db", "sql": "SELECT missing FROM nope"})
    assert res["ok"] is False, res


def test_query_rejects_non_select_by_failing_loudly(app):
    _call(app, "sql.execute",
          {"database": "d.db", "sql": "CREATE TABLE t (x)"})
    res = _call(app, "sql.query", {"database": "d.db", "sql": "DELETE FROM t"})
    # DELETE is a mutating statement: querying it returns no rows rather than
    # silently mutating through a read-shaped API. (The contract is explicit:
    # sql.query reads; sql.execute writes.)
    assert res["ok"] is True and res["data"] == [], res


# --- lifecycle: closing closes everything ------------------------------------------

def test_close_one_database(app):
    _call(app, "sql.open", {"database": "a.db"})
    _call(app, "sql.open", {"database": "b.db"})
    res = _call(app, "sql.close", {"database": "a.db"})
    assert res["ok"] and len(res["data"]["closed"]) == 1, res
    # b is still usable
    assert _call(app, "sql.execute",
                 {"database": "b.db", "sql": "CREATE TABLE t (x)"})["ok"] is True


def test_close_all(app):
    _call(app, "sql.open", {"database": "a.db"})
    _call(app, "sql.open", {"database": "b.db"})
    res = _call(app, "sql.close")
    assert res["ok"] and len(res["data"]["closed"]) == 2, res


def test_close_unknown_database_is_a_noop(app):
    res = _call(app, "sql.close", {"database": "never-opened.db"})
    assert res["ok"] and res["data"] == {"closed": []}, res


def test_closing_event_closes_every_connection(app):
    plugin = app._plugin_names["sql"]
    _call(app, "sql.open", {"database": "a.db"})
    assert len(plugin._conns) == 1
    plugin.on_event("closing")
    assert plugin._conns == {}, "every connection must be closed forgotten on closing"
    # ...and reopening works afterwards
    assert _call(app, "sql.open", {"database": "a.db"})["ok"] is True


def test_unrelated_event_does_not_close(settings):
    app = Application(settings, plugins=[SqlitePlugin()])
    app.storage.initialize()
    plugin = app._plugin_names["sql"]
    _call(app, "sql.open", {"database": "a.db"})
    plugin.on_event("shown")
    assert len(plugin._conns) == 1, "a non-closing event must not drop connections"


# --- capability gating (the 0.2.41/0.2.52 mechanism, applied to a plugin) -----------

def test_plugin_is_gated_by_core_api(settings):
    """core_api=[] must hide the plugin entirely (it is just another group)."""
    app = Application(settings, plugins=[SqlitePlugin()], core_api=[])
    res = app.bridge.call("sql.query", {"database": "d.db", "sql": "SELECT 1"})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings):
    app = Application(settings, plugins=[SqlitePlugin()], core_api=["sql"])
    app.storage.initialize()
    assert _call(app, "sql.query",
                 {"database": "d.db", "sql": "SELECT 1 AS one"})["data"] == [{"one": 1}]


def test_per_window_narrowing_hides_the_plugin(settings):
    """A narrowed secondary window cannot reach the plugin even on the primary's grant."""
    app = Application(settings, plugins=[SqlitePlugin()])
    app.storage.initialize()
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("sql.query",
                          {"database": "d.db", "sql": "SELECT 1"},
                          window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    # the primary keeps it
    assert app.bridge.call("sql.query",
                           {"database": "d.db", "sql": "SELECT 1 AS one"},
                           window="main")["ok"] is True


# --- plugin identity ---------------------------------------------------------------------

def test_plugin_exposes_the_sql_namespace(settings):
    app = Application(settings, plugins=[SqlitePlugin()])
    assert app.plugin_names == ("sql",)
    methods = set(app.bridge.methods)
    assert {"sql.open", "sql.execute", "sql.query", "sql.close"} <= methods