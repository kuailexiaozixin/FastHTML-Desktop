"""Ninth official plugin: scoped filesystem access (``fs`` namespace).

Before 0.2.76 the app's JavaScript had no file capability at all beyond the
core ``storage`` key-value JSON blob — Tauri ships ``tauri-plugin-fs`` for
exactly this, and an app that needs real files (exports, imports, caches)
had to hand-roll a business ``@api_method`` per operation.

This plugin is stdlib-only and **root-confined**, which is the boundary that
keeps it distinct from core ``storage``:

* core ``storage``  — a tiny JSON key-value blob under the data dir;
* this ``fs``       — real files, but ONLY under declared roots (default:
  the app data directory; an explicit ``roots=[...]`` REPLACES the default,
  following Tauri's allowlist stance).

Commands (all paths confined — see ``_resolve``):

    fs.list      {path}                  -> [{name, isDir, size, isSymlink, linkTarget}]
    fs.readText  {path}                  -> {"text"}
    fs.readFile  {path}                  -> {"dataB64"}
    fs.writeText {path, text}            -> {"written": n}
    fs.writeFile {path, dataB64}         -> {"written": n}
    fs.exists    {path}                  -> bool
    fs.mkdir     {path}                  -> {"created": true}
    fs.remove    {path, recursive?}      -> {"removed": bool}
    fs.copy      {from, to, overwrite?}  -> {"copied": true}        (0.2.85; overwrite 0.2.90)
    fs.move      {from, to}              -> {"moved": true}
    fs.stat      {path}                  -> {"isFile","isDir","size","modifiedMs","isSymlink","linkTarget"}
    fs.watch     {path, recursive?, debounceMs?} -> {"watchId"}   (0.2.80; debounce 0.2.83)
    fs.unwatch   {watchId}               -> {"removed": bool}
    fs.watchers                            -> [{watchId, path, recursive}]
    fs.capability                      -> {"available", "roots"}

Watch (0.2.80) polls a snapshot diff on a daemon thread and emits
``fs.changed`` {watchId, path, added, removed, modified} (POSIX relative
paths) through the bridge; ``closing`` stops every watcher.

Safety properties (each pinned by a test):

* **confinement before any I/O** — every path resolves inside a declared
  root (``..`` traversal and absolute-outside are refused BEFORE touching
  the filesystem, so the opener is never called);
* **size caps** — reads and writes refuse payloads over 16 MiB (a confined
  renderer must not be able to OOM the host by reading a huge file into a
  JSON string);
* **non-empty dir removal requires ``recursive: true``** — a stray remove
  can never cascade silently;
* **symlinks are first-class honesty** (0.2.118) — ``list``/``stat`` report
  ``isSymlink`` + the raw ``linkTarget`` instead of dressing a link up as
  its target; ``copy`` REFUSES a tree carrying a link out of the roots
  (copytree would otherwise disclose outside content into the root), while
  ``move`` stays allowed (it renames, discloses nothing, and the link stays
  inert under ``_resolve``);
* missing paths are ``NOT_FOUND`` (clearly distinct from ``INVALID_PARAMS``
  for malformed input).

Gating rides the SAME core_api mechanism (0.2.41/0.2.52).
"""
from __future__ import annotations

import base64
import binascii
import os
import stat as _stat
import threading
from pathlib import Path
from typing import Any, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin

_MAX_BYTES = 16 * 1024 * 1024
_POLL_INTERVAL_S = 0.25


class _Watcher:
    """One polling watcher (managed by ``FilesystemPlugin``)."""

    def __init__(self, watch_id: int, root: Path, recursive: bool,
                 quiet_s: float = 0.5) -> None:
        self.watch_id = watch_id
        self.root = root
        self.recursive = recursive
        self.snapshot: dict[str, tuple[bool, int, int]] = {}
        self.stop = threading.Event()
        # 0.2.83: debounce — changes coalesce until the tree is quiet for
        # quiet_s seconds. `pending_since` is the monotonic time of the first
        # un-emitted change, or None when nothing is pending.
        self.quiet_s = quiet_s
        self.pending_since: float | None = None


class FilesystemPlugin(Plugin):
    """Root-confined file access for the UI (app data dir by default)."""

    name = "fs"

    def __init__(self, roots: list[str | Path] | None = None) -> None:
        # None -> [app_data_dir] at setup; an explicit list REPLACES it.
        self._declared_roots: list[Path] | None = (
            [Path(r) for r in roots] if roots is not None else None
        )
        self._app: Any = None
        self._roots: list[Path] = []
        self._watchers: dict[int, _Watcher] = {}
        self._watch_lock = threading.RLock()
        self._next_watch_id = 1

    # --- Plugin protocol --------------------------------------------------------------

    def setup(self, app: Any) -> None:
        self._app = app
        settings = getattr(app, "settings", None)
        defaults = [Path(settings.app_data_dir)] if settings is not None else []
        declared = self._declared_roots if self._declared_roots is not None else defaults
        self._roots = [r.expanduser().resolve() for r in declared]

    def commands(self) -> Mapping[str, Any]:
        return {
            "capability": self._capability,
            "list": self._list,
            "readText": self._read_text,
            "readFile": self._read_file,
            "writeText": self._write_text,
            "writeFile": self._write_file,
            "exists": self._exists,
            "mkdir": self._mkdir,
            "remove": self._remove,
            "copy": self._copy,
            "move": self._move,
            "stat": self._stat,
            "watch": self._watch,
            "unwatch": self._unwatch,
            "watchers": self._watchers_list,
        }

    def on_event(self, event: str, *args: Any) -> None:
        # 0.2.80: no watcher thread may outlive the app.
        if event == "closing":
            self._stop_all_watchers()

    # --- plumbing -----------------------------------------------------------------------

    def _candidate(self, raw: Any) -> Path:
        """The UNRESOLVED path *raw* names inside a root (0.2.118 extraction).

        ``_resolve`` normalizes symlinks away; readers that must REPORT on
        the link itself (``stat``/``list`` honesty) need the pre-resolution
        candidate. Same validation of the raw string as ``_resolve``.
        """
        if not isinstance(raw, str) or not raw.strip():
            raise BridgeError("INVALID_PARAMS", f"path 必须是非空字符串，得到 {raw!r}")
        candidate = Path(raw.strip()).expanduser()
        if not candidate.is_absolute():
            if not self._roots:
                raise BridgeError("INVALID_PARAMS", "fs 插件未配置任何可写根目录（setup 未完成？）")
            candidate = self._roots[0] / candidate
        return candidate

    def _resolve(self, raw: Any) -> Path:
        """Resolve *raw* inside a declared root, or refuse before any I/O."""
        candidate = self._candidate(raw)
        resolved = candidate.resolve()
        for root in self._roots:
            if resolved.is_relative_to(root):
                return resolved
        raise BridgeError(
            "INVALID_PARAMS",
            f"path 超出允许的根目录：{raw!r}（解析为 {resolved}；roots={[str(r) for r in self._roots]}）",
        )

    def _require_inside(self, path: Path) -> None:
        """Re-check confinement for a path about to be written (defense in depth)."""
        for root in self._roots:
            if path.is_relative_to(root):
                return
        raise BridgeError("INVALID_PARAMS", f"path 超出允许的根目录：{path}")

    def _read_capped(self, path: Path) -> bytes:
        if not path.is_file():
            raise BridgeError("NOT_FOUND", f"文件不存在：{path}")
        size = path.stat().st_size
        if size > _MAX_BYTES:
            raise BridgeError(
                "INVALID_PARAMS",
                f"文件过大（{size} 字节 > 上限 {_MAX_BYTES}）：{path}",
            )
        return path.read_bytes()

    # --- commands ------------------------------------------------------------------------

    def _capability(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        return {"available": True, "roots": [str(r) for r in self._roots]}

    def _list(self, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        path = self._resolve(kwargs.get("path", args[0] if args else None))
        if not path.exists():
            raise BridgeError("NOT_FOUND", f"目录不存在：{path}")
        if not path.is_dir():
            raise BridgeError("INVALID_PARAMS", f"path 不是目录：{path}")
        entries = []
        for child in sorted(path.iterdir(), key=lambda p: p.name):
            # 0.2.118: a symlink is reported AS a link (its raw target), never
            # dressed up as the directory/file it points at.
            is_link = child.is_symlink()
            entries.append({
                "name": child.name,
                "isDir": child.is_dir(),
                "size": child.stat().st_size if child.is_file() else 0,
                "isSymlink": is_link,
                "linkTarget": os.readlink(child) if is_link else None,
            })
        return entries

    def _read_text(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        path = self._resolve(kwargs.get("path", args[0] if args else None))
        return {"text": self._read_capped(path).decode("utf-8", "replace")}

    def _read_file(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        path = self._resolve(kwargs.get("path", args[0] if args else None))
        return {"dataB64": base64.b64encode(self._read_capped(path)).decode("ascii")}

    def _write_bytes(self, path: Path, data: bytes) -> int:
        if len(data) > _MAX_BYTES:
            raise BridgeError(
                "INVALID_PARAMS",
                f"写入内容过大（{len(data)} 字节 > 上限 {_MAX_BYTES}）",
            )
        self._require_inside(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # 0.2.144: atomic write — tmp + fsync + os.replace. A crash mid-write
        # (kill, disk full) must never leave a truncated file where the old
        # content was; the same discipline json_store already applies.
        temporary = path.with_name(path.name + ".part")
        try:
            with temporary.open("wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        except BaseException:
            try:
                temporary.unlink()
            except OSError:
                pass
            raise
        return len(data)

    def _write_text(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        path = self._resolve(kwargs.get("path", args[0] if args else None))
        text = kwargs.get("text", args[1] if len(args) > 1 else None)
        if not isinstance(text, str):
            raise BridgeError("INVALID_PARAMS", f"text 必须是字符串，得到 {text!r}")
        return {"written": self._write_bytes(path, text.encode("utf-8"))}

    def _write_file(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        path = self._resolve(kwargs.get("path", args[0] if args else None))
        data_b64 = kwargs.get("dataB64", args[1] if len(args) > 1 else None)
        if not isinstance(data_b64, str) or not data_b64.strip():
            raise BridgeError("INVALID_PARAMS", f"dataB64 必须是非空 base64 字符串，得到 {data_b64!r}")
        try:
            data = base64.b64decode(data_b64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise BridgeError("INVALID_PARAMS", f"dataB64 不是合法 base64：{exc}") from exc
        return {"written": self._write_bytes(path, data)}

    def _exists(self, *args: Any, **kwargs: Any) -> bool:
        return self._resolve(kwargs.get("path", args[0] if args else None)).exists()

    def _mkdir(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        path = self._resolve(kwargs.get("path", args[0] if args else None))
        existed = path.is_dir()
        path.mkdir(parents=True, exist_ok=True)
        return {"created": not existed}

    def _remove(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        path = self._resolve(kwargs.get("path", args[0] if args else None))
        recursive = bool(kwargs.get("recursive", args[1] if len(args) > 1 else False))
        if not path.exists():
            return {"removed": False}
        if path.is_dir():
            remaining = list(path.iterdir())
            if remaining and not recursive:
                raise BridgeError(
                    "INVALID_PARAMS",
                    f"目录非空，删除需 recursive=true：{path}（{len(remaining)} 项）",
                )
            if recursive:
                import shutil
                shutil.rmtree(path)
            else:
                path.rmdir()
        else:
            path.unlink()
        return {"removed": True}

    def _copy_move_paths(self, kwargs: Mapping[str, Any], args: tuple) -> tuple[Path, Path]:
        """Resolve+validate a (from, to) pair for copy/move (shared guards)."""
        src = self._resolve(kwargs.get("from", args[0] if args else None))
        dst = self._resolve(kwargs.get("to", args[1] if len(args) > 1 else None))
        if src == dst:
            raise BridgeError("INVALID_PARAMS", f"源与目标相同：{src}（已拒绝自拷贝/自移动）")
        if not src.exists():
            raise BridgeError("NOT_FOUND", f"源路径不存在：{src}")
        return src, dst

    def _check_tree_links(self, src: Path) -> None:
        """Refuse a copy whose tree contains a symlink pointing outside the roots.

        0.2.118: ``shutil.copytree`` (symlinks=False) copies the CONTENTS of
        symlinked files and descends into symlinked directories — a tree
        carrying ``link -> /outside`` would disclose outside content into the
        root. Walk the tree (never descending INTO a symlinked dir: the link
        itself is what we inspect) and refuse, naming the offending entry.
        Links resolving INSIDE the roots copy their content as before.
        """
        for dirpath, dirnames, filenames in os.walk(src):
            for name in dirnames + filenames:
                entry = Path(dirpath) / name
                if not entry.is_symlink():
                    continue
                resolved = entry.resolve()
                if not any(resolved.is_relative_to(root) for root in self._roots):
                    rel = entry.relative_to(src).as_posix()
                    raise BridgeError(
                        "INVALID_PARAMS",
                        f"拒绝拷贝：目录树内符号链接指向根目录之外：{rel}"
                        f"（解析为 {resolved}；删除该链接或改指向根内后再拷贝）",
                    )

    def _copy(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        """Copy a file (metadata preserved) or a directory tree.

        0.2.90: overwriting is now EXPLICIT. ``overwrite: true`` is required
        to replace an existing file (or merge into an existing directory);
        without it an existing target is refused with both sides intact —
        the pre-0.2.90 silent file overwrite is gone.
        """
        import shutil

        overwrite = kwargs.get("overwrite", False)
        if not isinstance(overwrite, bool):
            raise BridgeError("INVALID_PARAMS", f"overwrite 必须是布尔值，得到 {overwrite!r}")
        src, dst = self._copy_move_paths(kwargs, args)
        if src.is_dir():
            # 0.2.118: copytree follows symlinked entries' CONTENTS — a tree
            # carrying a link out of the roots would copy outside content
            # INTO the root. Refuse such trees (name the offending entry);
            # a move needs no such check (it renames, discloses nothing, and
            # the link stays inert under _resolve).
            self._check_tree_links(src)
            if dst.exists():
                if not overwrite:
                    raise BridgeError(
                        "INVALID_PARAMS",
                        f"目标目录已存在，拒绝递归拷贝覆盖：{dst}（请换一个新目标名，或传 overwrite=true 合并）",
                    )
                if not dst.is_dir():
                    raise BridgeError(
                        "INVALID_PARAMS", f"目标是文件，源是目录，拒绝拷贝：{dst}")
                shutil.copytree(src, dst, dirs_exist_ok=True)
                return {"copied": True}
            shutil.copytree(src, dst)
            return {"copied": True}
        if dst.is_dir():
            raise BridgeError("INVALID_PARAMS", f"目标是目录，源是文件：{dst}")
        if dst.exists() and not overwrite:
            raise BridgeError(
                "INVALID_PARAMS",
                f"目标文件已存在，拒绝覆盖：{dst}（覆盖请传 overwrite=true）",
            )
        self._require_inside(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        # 0.2.146: atomic copy — copy2 to a temp sibling (preserves metadata)
        # then os.replace, so a crash mid-copy never truncates the destination.
        temporary = dst.with_name(dst.name + ".part")
        try:
            shutil.copy2(src, temporary)
            os.replace(temporary, dst)
        except BaseException:
            try:
                temporary.unlink()
            except OSError:
                pass
            raise
        return {"copied": True}

    def _move(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        """Move a file or directory; refuses to overwrite any existing target.

        0.2.90: ``overwrite: true`` is refused explicitly — move-overwrite is
        delete-then-move in disguise; delete the target first if that is
        really what you meant.
        """
        import shutil

        if kwargs.get("overwrite") is True:
            raise BridgeError(
                "INVALID_PARAMS",
                "fs.move 不支持覆盖：目标已存在时拒绝移动（请先 fs.remove 目标，或换目标名）",
            )
        src, dst = self._copy_move_paths(kwargs, args)
        if dst.exists():
            raise BridgeError(
                "INVALID_PARAMS",
                f"目标已存在，拒绝移动覆盖：{dst}（先删除或换目标名）",
            )
        self._require_inside(dst)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return {"moved": True}

    def _stat(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        raw = kwargs.get("path", args[0] if args else None)
        path = self._resolve(raw)
        if not path.exists():
            raise BridgeError("NOT_FOUND", f"路径不存在：{path}")
        info = path.stat()
        # 0.2.118: the resolved path is the TARGET's truth; the link itself is
        # visible only on the unresolved candidate, so report both honestly.
        candidate = self._candidate(raw)
        is_link = candidate.is_symlink()
        return {
            "isFile": path.is_file(),
            "isDir": path.is_dir(),
            "size": info.st_size if path.is_file() else 0,
            "modifiedMs": int(info.st_mtime * 1000),
            "isSymlink": is_link,
            "linkTarget": os.readlink(candidate) if is_link else None,
        }

    # --- watch (0.2.80: polling snapshot diff, stdlib-only) --------------------------------

    def _snapshot(self, root: Path, recursive: bool) -> dict[str, tuple[bool, int, int]]:
        """``{posix_relpath: (is_dir, mtime_ns, size)}`` for *root*.

        The watched root itself is not an entry; every descendant is.
        Unreadable entries are skipped (a vanished file mid-scan is a race
        the next poll resolves).
        """
        result: dict[str, tuple[bool, int, int]] = {}

        def _record(p: Path) -> None:
            try:
                # 0.2.118: lstat (never follows) so a symlink entry records
                # THE LINK's own mtime/size and its raw target — retargeting
                # a link is then a detectable change, and an outward link is
                # never mistaken for the (outside) entry it points at.
                info = p.lstat()
            except OSError:
                return
            key = p.relative_to(root).as_posix()
            is_link = _stat.S_ISLNK(info.st_mode)
            link_target = os.readlink(p) if is_link else ""
            result[key] = (
                False if is_link else p.is_dir(),
                info.st_mtime_ns,
                info.st_size if (is_link or p.is_file()) else 0,
                link_target,
            )

        if recursive:
            for dirpath, dirnames, filenames in os.walk(root):
                for name in dirnames + filenames:
                    _record(Path(dirpath) / name)
        elif root.is_dir():
            for child in root.iterdir():
                _record(child)
        return result

    def _scan_once(self, watcher: _Watcher, now: float | None = None) -> dict[str, Any] | None:
        """Poll once; on a settled change, advance the snapshot and return the payload.

        0.2.83 debounce: a change does not emit immediately — it arms
        ``pending_since`` and the diff keeps accumulating against the last
        EMITTED snapshot until the tree is quiet for ``watcher.quiet_s``.
        A tree that reverts to the snapshot inside the window emits nothing.
        ``now`` is injectable for deterministic tests (monotonic otherwise).
        """
        import time as _time

        fresh = self._snapshot(watcher.root, watcher.recursive)
        old = watcher.snapshot
        if fresh == old:
            watcher.pending_since = None      # reverted (or never changed)
            return None
        moment = _time.monotonic() if now is None else now
        if watcher.pending_since is None:
            watcher.pending_since = moment
        if watcher.quiet_s > 0 and (moment - watcher.pending_since) < watcher.quiet_s:
            return None                       # still inside the quiet window
        added = sorted(set(fresh) - set(old))
        removed = sorted(set(old) - set(fresh))
        modified = sorted(k for k in fresh.keys() & old.keys() if fresh[k] != old[k])
        watcher.snapshot = fresh
        watcher.pending_since = None
        if not (added or removed or modified):   # pragma: no cover - fresh != old implies a diff
            return None
        return {
            "watchId": watcher.watch_id,
            "path": str(watcher.root),
            "added": added,
            "removed": removed,
            "modified": modified,
        }

    def _watch_loop(self, watcher: _Watcher) -> None:
        while not watcher.stop.wait(_POLL_INTERVAL_S):
            try:
                payload = self._scan_once(watcher)
            except Exception:
                continue    # a scan failure must never kill the watcher thread
            if payload is not None and self._app is not None:
                try:
                    self._app.bridge.emit("fs.changed", payload)
                except Exception:
                    pass    # 0.2.30: the emit path never raises into a thread

    def _watch(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        path = self._resolve(kwargs.get("path", args[0] if args else None))
        recursive = kwargs.get("recursive", args[1] if len(args) > 1 else False)
        if not isinstance(recursive, bool):
            raise BridgeError("INVALID_PARAMS", f"recursive 必须是布尔值，得到 {recursive!r}")
        # 0.2.83: debounce window in milliseconds (0 = emit on first sight).
        debounce_ms = kwargs.get("debounceMs", 500)
        if isinstance(debounce_ms, bool) or not isinstance(debounce_ms, (int, float)):
            raise BridgeError("INVALID_PARAMS", f"debounceMs 必须是数字，得到 {debounce_ms!r}")
        if not (0 <= float(debounce_ms) <= 5000):
            raise BridgeError(
                "INVALID_PARAMS", f"debounceMs 必须在 [0, 5000] 内，得到 {debounce_ms!r}")
        if not path.exists():
            raise BridgeError("NOT_FOUND", f"路径不存在：{path}")
        if not path.is_dir():
            raise BridgeError("INVALID_PARAMS", f"watch 只支持目录，得到文件：{path}")
        watcher = _Watcher(0, path, recursive, quiet_s=float(debounce_ms) / 1000.0)
        watcher.snapshot = self._snapshot(path, recursive)
        with self._watch_lock:
            watcher.watch_id = self._next_watch_id
            self._next_watch_id += 1
            self._watchers[watcher.watch_id] = watcher
        threading.Thread(target=self._watch_loop, args=(watcher,),
                         daemon=True, name=f"fasthtml-fs-watch-{watcher.watch_id}").start()
        return {"watchId": watcher.watch_id}

    def _unwatch(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        watch_id = kwargs.get("watchId", kwargs.get("id", args[0] if args else None))
        if isinstance(watch_id, bool) or not isinstance(watch_id, int):
            raise BridgeError("INVALID_PARAMS", f"watchId 必须是整数，得到 {watch_id!r}")
        with self._watch_lock:
            watcher = self._watchers.pop(watch_id, None)
        if watcher is None:
            return {"removed": False}
        watcher.stop.set()
        return {"removed": True}

    def _watchers_list(self, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
        with self._watch_lock:
            return [
                {"watchId": w.watch_id, "path": str(w.root), "recursive": w.recursive}
                for w in sorted(self._watchers.values(), key=lambda x: x.watch_id)
            ]

    def _stop_all_watchers(self) -> None:
        with self._watch_lock:
            watchers = list(self._watchers.values())
            self._watchers.clear()
        for watcher in watchers:
            watcher.stop.set()