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

    fs.list      {path}                  -> [{name, isDir, size}]
    fs.readText  {path}                  -> {"text"}
    fs.readFile  {path}                  -> {"dataB64"}
    fs.writeText {path, text}            -> {"written": n}
    fs.writeFile {path, dataB64}         -> {"written": n}
    fs.exists    {path}                  -> bool
    fs.mkdir     {path}                  -> {"created": true}
    fs.remove    {path, recursive?}      -> {"removed": bool}
    fs.stat      {path}                  -> {"isFile","isDir","size","modifiedMs"}
    fs.capability                      -> {"available", "roots"}

Safety properties (each pinned by a test):

* **confinement before any I/O** — every path resolves inside a declared
  root (``..`` traversal and absolute-outside are refused BEFORE touching
  the filesystem, so the opener is never called);
* **size caps** — reads and writes refuse payloads over 16 MiB (a confined
  renderer must not be able to OOM the host by reading a huge file into a
  JSON string);
* **non-empty dir removal requires ``recursive: true``** — a stray remove
  can never cascade silently;
* missing paths are ``NOT_FOUND`` (clearly distinct from ``INVALID_PARAMS``
  for malformed input).

Gating rides the SAME core_api mechanism (0.2.41/0.2.52).
"""
from __future__ import annotations

import base64
import binascii
from pathlib import Path
from typing import Any, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin

_MAX_BYTES = 16 * 1024 * 1024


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
            "stat": self._stat,
        }

    # --- plumbing -----------------------------------------------------------------------

    def _resolve(self, raw: Any) -> Path:
        """Resolve *raw* inside a declared root, or refuse before any I/O."""
        if not isinstance(raw, str) or not raw.strip():
            raise BridgeError("INVALID_PARAMS", f"path 必须是非空字符串，得到 {raw!r}")
        candidate = Path(raw.strip()).expanduser()
        if not candidate.is_absolute():
            if not self._roots:
                raise BridgeError("INVALID_PARAMS", "fs 插件未配置任何可写根目录（setup 未完成？）")
            candidate = self._roots[0] / candidate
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
            entries.append({
                "name": child.name,
                "isDir": child.is_dir(),
                "size": child.stat().st_size if child.is_file() else 0,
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
        path.write_bytes(data)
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

    def _stat(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        path = self._resolve(kwargs.get("path", args[0] if args else None))
        if not path.exists():
            raise BridgeError("NOT_FOUND", f"路径不存在：{path}")
        info = path.stat()
        return {
            "isFile": path.is_file(),
            "isDir": path.is_dir(),
            "size": info.st_size if path.is_file() else 0,
            "modifiedMs": int(info.st_mtime * 1000),
        }