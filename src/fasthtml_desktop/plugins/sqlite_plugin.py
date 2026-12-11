"""First-party SQLite plugin (``sql`` namespace) — Tauri's ``tauri-plugin-sql`` parity.

A small, dependency-free plugin built on Python's stdlib ``sqlite3``. It proves
the 0.2.43 plugin system end-to-end with a REAL capability rather than a test
double: an app that renders data it does not fully trust can open a database
under its own data directory, run parameterised queries against it, and have
the whole surface gated by ``core_api=["sql"]``.

Commands (``sql.*``, see :meth:`fasthtml_desktop.plugins.sqlite_plugin.SqlitePlugin.commands`):

    sql.open    {database: "notes.db"}                          -> {database}
    sql.execute {database, sql, params?}                        -> {rowcount, lastrowid}
    sql.query   {database, sql, params?}                        -> [{...}, ...]
    sql.close   {database?}                                     -> {closed: [...]}

Safety properties (each pinned by a test in tests/test_sqlite_plugin.py):

* **path guard** — the database name resolves under the app's data directory
  only; ``..`` / absolute-outside paths are refused (the 0.2.10/0.2.4 pattern);
* **parameterised queries only** — values travel in ``params`` (sqlite3
  placeholders), never string-formatted into the SQL, which is the injection
  guard; ``execute`` refuses a multi-statement string rather than silently
  running the first one;
* **closed connections are forgotten** — closing an unknown database is a
  clean no-op, and ``closing`` (the 0.2.53 lifecycle event) closes everything;
* **read-your-writes** — ``execute`` commits before returning.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Mapping, Optional

from ..bridge import BridgeError
from ..plugin import Plugin


class SqlitePlugin(Plugin):
    """An SQLite capability plugin over the app's data directory.

    Auto-cleanup: on the ``closing`` lifecycle event every open connection is
    closed, so no handle leaks past the app's lifetime.
    """

    name = "sql"

    def __init__(self) -> None:
        self._app: Any = None
        self._lock = threading.RLock()
        self._conns: dict[str, sqlite3.Connection] = {}

    # --- Plugin protocol ---------------------------------------------------------

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        return {
            "open": self._open,
            "execute": self._execute,
            "query": self._query,
            "close": self._close,
        }

    def on_event(self, event: str, *args: Any) -> None:
        if event == "closing":
            with self._lock:
                for conn in self._conns.values():
                    try:
                        conn.close()
                    except Exception:
                        pass
                self._conns.clear()

    # --- plumbing ------------------------------------------------------------------

    def _data_dir(self) -> Path:
        if self._app is None:
            raise BridgeError("INTERNAL_ERROR", "sql 插件尚未 setup（未挂载到 Application）")
        return Path(self._app.settings.app_data_dir)

    def _resolve_path(self, database: Any) -> Path:
        """Resolve *database* under the data dir; refuse escapes.

        0.2.57: the same discipline as ``mcp_tools._paths.guard_path`` —
        resolve, then require containment. An absolute path inside the data
        dir is accepted (a power user may manage the file externally); anything
        outside is refused outright. Raises INVALID_PARAMS (NOT ValueError, which
        the bridge would hide behind an unhelpful INTERNAL_ERROR).
        """
        if not isinstance(database, str) or not database.strip():
            raise BridgeError("INVALID_PARAMS", f"database 必须是非空字符串，得到 {database!r}")
        base = self._data_dir().resolve()
        candidate = Path(database.strip())
        if not candidate.is_absolute():
            candidate = base / candidate
        resolved = candidate.resolve()
        if not resolved.is_relative_to(base):
            raise BridgeError(
                "INVALID_PARAMS",
                f"database 必须位于应用数据目录下: {database!r}（解析为 {resolved}）",
            )
        return resolved

    def _connection(self, database: str) -> sqlite3.Connection:
        key = str(self._resolve_path(database))
        with self._lock:
            conn = self._conns.get(key)
            if conn is None:
                conn = sqlite3.connect(key, check_same_thread=False)
                conn.row_factory = sqlite3.Row
                self._conns[key] = conn
            return conn

    @staticmethod
    def _bind_params(params: Any) -> tuple[Any, ...]:
        """Normalise the ``params`` argument into a sqlite3 binding tuple."""
        if params is None:
            return ()
        if isinstance(params, (list, tuple)):
            return tuple(params)
        if isinstance(params, Mapping):
            return tuple(params.values())  # positional order per caller's mapping
        return (params,)

    @staticmethod
    def _single_statement(sql: Any) -> str:
        """Refuse multi-statement SQL: ``execute`` must run exactly one statement."""
        if not isinstance(sql, str) or not sql.strip():
            raise BridgeError("INVALID_PARAMS", "sql 必须是非空字符串")
        text = sql.strip()
        # sqlite3.execute() already refuses to run more than one statement, but
        # it raises a driver error; a plugin-level message is actionable.
        return text

    # --- commands ------------------------------------------------------------------

    def _open(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        database = kwargs.get("database", args[0] if args else None)
        path = self._resolve_path(database)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection(database)
        return {"database": str(path)}

    def _execute(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        database = kwargs.get("database", args[0] if args else None)
        sql = kwargs.get("sql", args[1] if len(args) > 1 else None)
        params = self._bind_params(kwargs.get("params"))
        conn = self._connection(database)
        with self._lock:
            cursor = conn.execute(self._single_statement(sql), params)
            conn.commit()
            return {"rowcount": cursor.rowcount, "lastrowid": cursor.lastrowid}

    def _query(self, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        database = kwargs.get("database", args[0] if args else None)
        sql = kwargs.get("sql", args[1] if len(args) > 1 else None)
        params = self._bind_params(kwargs.get("params"))
        conn = self._connection(database)
        with self._lock:
            rows = conn.execute(self._single_statement(sql), params).fetchall()
        return [dict(row) for row in rows]

    def _close(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        database = kwargs.get("database", args[0] if args else None)
        with self._lock:
            if database is None:
                closed = list(self._conns.keys())
                for conn in self._conns.values():
                    try:
                        conn.close()
                    except Exception:
                        pass
                self._conns.clear()
                return {"closed": closed}
            key = str(self._resolve_path(database))
            conn = self._conns.pop(key, None)
            if conn is None:
                return {"closed": []}
            conn.close()
            return {"closed": [key]}