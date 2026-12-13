# [vendored from kuailexiaozixin/PPX (AGPL-3.0)] Adapted: package renamed ppx_py -> fasthtml_desktop; attribution preserved.
# Source: https://github.com/kuailexiaozixin/PPX
"""Atomic JSON key/value storage kept outside the application bundle."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from ..bridge import BridgeError

# 0.2.150: storage values are capped. The fs plugin caps payloads at 16 MiB
# and process.run caps its streams; storage had NO cap — a confined renderer
# could make the host serialise (and fsync) a multi-hundred-MB JSON blob in
# one RPC call. Storage is a tiny app-config blob; 1 MiB is generous and
# bounds the damage.
MAX_VALUE_BYTES = 1 * 1024 * 1024


class JsonStorage:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()

    def initialize(self) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if not self.path.exists():
                self._write({})

    def get(self, key: str, default: Any = None) -> Any:
        self._validate_key(key)
        return self._read().get(key, default)

    def set(self, key: str, value: Any) -> bool:
        self._validate_key(key)
        self._validate_value(value)
        with self._lock:
            data = self._read()
            data[key] = value
            self._write(data)
        return True

    def delete(self, key: str) -> bool:
        self._validate_key(key)
        with self._lock:
            data = self._read()
            if key not in data:
                # 0.2.33：键不存在时不要写盘。旧实现无条件 _write(data)——每次
                # 删除不存在的键都要付一次 fsync + os.replace 的全量重写代价
                # （大 storage.json 上尤其离谱），且会让「删除缺失键」在只读
                # 磁盘上也失败。dict.pop 对缺失键本就不改语义，这里对齐。
                return False
            data.pop(key, None)
            self._write(data)
            return True

    def _read(self) -> dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                return {}
            with self.path.open("r", encoding="utf-8") as stream:
                value = json.load(stream)
            if not isinstance(value, dict):
                raise ValueError(f"存储文件根节点必须是对象: {self.path}")
            return value

    def _write(self, value: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".part")
        # 0.2.21：原子写必须自己打扫。旧实现在 temporary.open → os.replace 之间
        # 任何一步失败（flush/fsync 遇磁盘满、dump 序列化失败、进程被 kill）都会
        # 留下一个孤立的 `<name>.part` 残file；反复失败会让应用数据目录累积残file
        # （虽然下一条写会用 "w" 截断复用它，但写入一直失败时它会一直留着）。
        # 现在失败即 unlink 临时文件再抛，成功才 os.replace。
        try:
            with temporary.open("w", encoding="utf-8") as stream:
                json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
        except BaseException:
            try:
                temporary.unlink()
            except OSError:
                pass
            raise

    @staticmethod
    def _validate_key(key: Any) -> None:
        if not isinstance(key, str):
            raise BridgeError("INVALID_PARAMS", "存储键必须是字符串")
        # 0.2.9：键名安全加固。旧实现只查「是字符串」，允许空串/`.`/`..`/含
        # 控制字符的键名——这些键写进 JSON 后，`.`/`..` 与某些 JSON 路径
        # 库的键解析语义撞车（`$..` 通配、`$.` 根），且空键在 dict 里合法但
        # 在「按路径取键」的调用方那里是静默 bug。现在拒绝：空串、仅
        # 空白、含 \n\r\0、以及 `.`/`..`（目录穿越语义）。合法业务键
        # （theme、user.settings、my.key 等）不受影响——只有「恰好等于」
        # `.`/`..` 才被拒，含点号的正常键名（a.b.c）照常。
        text = key
        if not text.strip():
            raise BridgeError("INVALID_PARAMS", "存储键不能是空串或纯空白")
        if text in (".", ".."):
            raise BridgeError("INVALID_PARAMS", "存储键不能是 . 或 ..（路径穿越语义）")
        if any(c in text for c in "\n\r\0"):
            raise BridgeError("INVALID_PARAMS", "存储键不能含换行或 NUL 控制字符")

    @staticmethod
    def _validate_value(value: Any) -> None:
        try:
            serialized = json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise BridgeError("INVALID_PARAMS", "存储值必须是可序列化的标准 JSON 数据") from exc
        # 0.2.150: cap by SERIALISED bytes (what actually gets written).
        if len(serialized.encode("utf-8")) > MAX_VALUE_BYTES:
            raise BridgeError(
                "INVALID_PARAMS",
                f"存储值序列化后过大（{len(serialized.encode('utf-8'))} 字节 > 上限 {MAX_VALUE_BYTES}）",
            )
