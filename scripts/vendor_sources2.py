"""Vendoring pass 2 — storage, services, desktop bridge, MCP roles, packaging,
settings. All bodies are the upstream source verbatim (package rename only).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "fasthtml_desktop"
PPX = "kuailexiaozixin/PPX (AGPL-3.0)"
WES = "kuailexiaozixin/wesktop (MIT)"
HP = f'"""[vendored from {PPX}] Adapted: package renamed ppx_py -> fasthtml_desktop; attribution preserved.\nSource: https://github.com/kuailexiaozixin/PPX """\n\n'
HW = f'"""[vendored from {WES}] Adapted for FastHTML-Desktop; MIT notice preserved.\nSource: https://github.com/kuailexiaozixin/wesktop """\n\n'


def write(rel, header, body):
    p = PKG / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    body = body.replace("ppx_py", "fasthtml_desktop").replace("PPX", "FastHTML-Desktop").replace("ppx.toml", "forge.toml")
    p.write_text(header + body.lstrip("\n"), encoding="utf-8")
    print("wrote", p.relative_to(ROOT))


write("storage/__init__.py", HP, 'from .json_store import JsonStorage\n\n__all__ = ["JsonStorage"]\n')
write("storage/json_store.py", HP, r'''
"""Atomic JSON key/value storage kept outside the application bundle."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

from ..bridge import BridgeError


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
            existed = key in data
            data.pop(key, None)
            self._write(data)
        return existed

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
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, self.path)

    @staticmethod
    def _validate_key(key: Any) -> None:
        if not isinstance(key, str):
            raise BridgeError("INVALID_PARAMS", "存储键必须是字符串")

    @staticmethod
    def _validate_value(value: Any) -> None:
        try:
            json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise BridgeError("INVALID_PARAMS", "存储值必须是可序列化的标准 JSON 数据") from exc
''')

write("services/__init__.py", HP, 'from .system import SystemService\n\n__all__ = ["SystemService"]\n')
write("services/system.py", HP, r'''
"""Built-in operating-system APIs."""

from __future__ import annotations

import getpass
import os
import platform
import subprocess
import webbrowser
from pathlib import Path
from typing import Any, Callable, Optional

from ..bridge import BridgeError
from ..settings import Settings


class SystemService:
    def __init__(self, settings: Settings, window: Callable[[], Any]) -> None:
        self.settings = settings
        self._window = window

    def get_app_info(self) -> dict[str, str]:
        return {
            "name": self.settings.project.name,
            "version": self.settings.project.version,
            "frameworkVersion": self.settings.framework.python,
        }

    @staticmethod
    def get_owner() -> str:
        return getpass.getuser()

    @staticmethod
    def open_path(path: str) -> bool:
        if not isinstance(path, str) or not path.strip():
            raise BridgeError("INVALID_PARAMS", "path 必须是非空路径或网址")
        if path.startswith(("http://", "https://")):
            return bool(webbrowser.open(path))
        target = str(Path(path).expanduser().resolve())
        system = platform.system()
        if system == "Darwin":
            return subprocess.call(["open", target]) == 0
        if system == "Windows":
            os.startfile(target)
            return True
        if system == "Linux":
            return subprocess.call(["xdg-open", target]) == 0
        return False

    def open_file_dialog(self, file_types=None, directory: str = "", multiple: bool = True) -> list:
        import webview
        window = self._require_window()
        result = window.create_file_dialog(
            dialog_type=webview.OPEN_DIALOG, directory=directory,
            allow_multiple=multiple, file_types=tuple(file_types or ["All files (*.*)"]),
        )
        if isinstance(result, (str, Path)):
            result = [result]
        return [
            {"filename": Path(i).name, "ext": Path(i).suffix, "dir": str(Path(i).parent), "path": str(i)}
            for i in (result or [])
        ]

    def save_file_dialog(self, filename: str = "", file_types=None, directory: str = "") -> str:
        result = self._require_window().create_file_dialog(
            dialog_type=webview.SAVE_DIALOG, directory=directory,
            save_filename=filename, file_types=tuple(file_types or ["All files (*.*)"]),
        )
        return str(result[0]) if isinstance(result, (tuple, list)) and result else str(result or "")

    def select_directory(self, directory: str = "") -> str:
        result = self._require_window().create_file_dialog(dialog_type=webview.FOLDER_DIALOG, directory=directory)
        return str(result[0]) if isinstance(result, (tuple, list)) and result else str(result or "")

    def get_window_state(self) -> dict[str, Any]:
        window = self._require_window()
        return {"x": int(window.x), "y": int(window.y), "width": int(window.width),
                "height": int(window.height), "onTop": bool(window.on_top)}

    def minimize_window(self) -> bool:
        self._require_window().minimize(); return True

    def maximize_window(self) -> bool:
        self._require_window().maximize(); return True

    def restore_window(self) -> bool:
        self._require_window().restore(); return True

    def toggle_fullscreen(self) -> bool:
        self._require_window().toggle_fullscreen(); return True

    def close_window(self) -> bool:
        self._require_window().destroy(); return True

    def _require_window(self) -> Any:
        window = self._window()
        if window is None:
            raise BridgeError("WINDOW_NOT_READY", "窗口尚未创建")
        return window
''')

# desktop/runtime_bridge.py — from wesktop runtime_bridge.py (MIT)
write("desktop/runtime_bridge.py", HW, r'''
"""Host-side native bridge for build-change reload (vendored from wesktop).

Every function takes a duck-typed pywebview window, so it imports no pywebview
and no GUI. Build ids have NO ordering: reload happens on a DIFFERENT id.
"""
from __future__ import annotations

import json
import logging
import urllib.request
from typing import Any, Callable

log = logging.getLogger(__name__)
_FOCUS_EVENT_CANDIDATES = ("focused", "focus", "activated")
_CLEAR_CACHES_JS = "(function(){if(window.caches){caches.keys().then(function(ks){ks.forEach(function(k){caches.delete(k);});});}})();"

__all__ = ["reload", "clear_web_cache", "fetch_build_id", "check_and_reload", "install_focus_poll"]


def reload(window: Any) -> None:
    window.evaluate_js("location.reload()")


def clear_web_cache(window: Any) -> bool:
    native = getattr(window, "clear_cache", None)
    if callable(native):
        native()
        return True
    window.evaluate_js(_CLEAR_CACHES_JS)
    return False


def fetch_build_id(version_url: str, *, timeout: float = 2.0) -> str | None:
    try:
        with urllib.request.urlopen(version_url, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        build_id = payload.get("build_id")
        return build_id if isinstance(build_id, str) else None
    except Exception:
        log.debug("build id probe failed for %s", version_url, exc_info=True)
        return None


def check_and_reload(window, version_url, last_build_id, *, clear_cache=True, timeout=2.0):
    current = fetch_build_id(version_url, timeout=timeout)
    if current is None:
        return last_build_id
    if last_build_id is not None and current != last_build_id:
        if clear_cache:
            clear_web_cache(window)
        reload(window)
    return current


def install_focus_poll(window, version_url, *, on_change=None, initial_build_id=None, timeout=2.0) -> bool:
    events = getattr(window, "events", None)
    if events is None:
        return False
    state = {"build_id": initial_build_id}

    def _handler(*_args):
        new_id = check_and_reload(window, version_url, state["build_id"], timeout=timeout)
        if new_id is not None and new_id != state["build_id"]:
            state["build_id"] = new_id
            if on_change is not None:
                on_change(new_id)

    for name in _FOCUS_EVENT_CANDIDATES:
        event = getattr(events, name, None)
        iadd = getattr(event, "__iadd__", None) if event is not None else None
        if iadd is not None:
            setattr(events, name, iadd(_handler))
            return True
    return False
''')

write("desktop/__init__.py", HW, "")

# mcp/roles.py — from wesktop mcp.py (MIT)
write("mcp/roles.py", HW, r'''
"""Agent role registry (vendored from wesktop mcp.py, MIT).

Roles map to a permission level plus the tool allow-list. Unknown roles fall
back to the least-privileged read-only role.
"""
from __future__ import annotations

from dataclasses import dataclass, field

@dataclass(frozen=True)
class Role:
    name: str
    level: str
    tools: tuple[str, ...] = field(default_factory=tuple)

    def allows(self, tool: str) -> bool:
        return self.level == "everything" or tool in self.tools

ROLES: dict[str, Role] = {
    "implementor": Role("implementor", "read-write",
        ("read_file", "write_file", "edit_file", "list_files", "search_files",
         "git_status", "git_diff", "git_commit", "git_log", "run_tests", "ask_user")),
    "auditor": Role("auditor", "read-only",
        ("read_file", "list_files", "search_files", "git_status", "git_diff",
         "git_log", "run_tests", "ask_user")),
    "reviewer": Role("reviewer", "read-only",
        ("read_file", "list_files", "search_files", "git_diff", "git_log",
         "post_review_comment", "ask_user")),
    "deployer": Role("deployer", "everything", ()),
}
DEFAULT_ROLE = "auditor"

def role(name: str | None) -> Role:
    return ROLES.get(name or "", ROLES[DEFAULT_ROLE])
''')

# pkg/spec.py — from PPX packaging/spec.py (AGPL)
write("pkg/spec.py", HP, r'''
"""Generate PyInstaller spec inside build/cache (vendored from PPX)."""
from __future__ import annotations

import platform
from pathlib import Path
from ..settings import Settings


def create_entry(root: Path) -> Path:
    cache = root / "build" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    entry = cache / "forge_entry.py"
    entry.write_text(
        "from fasthtml_desktop.runtime import run_project\n\n"
        "if __name__ == '__main__':\n"
        "    run_project()\n",
        encoding="utf-8",
    )
    return entry


def create_spec(root: Path, settings: Settings, console: bool) -> Path:
    cache = root / "build" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    spec_path = cache / "forge.spec"
    entry = create_entry(root)
    system = platform.system()
    icon_suffix = {"Darwin": "icns", "Windows": "ico"}.get(system, "png")
    icon = settings.asset_dir / f"logo.{icon_suffix}"
    if not icon.is_file():
        raise FileNotFoundError(f"缺少打包图标: {icon}")
    if not settings.frontend_dir.is_dir():
        raise FileNotFoundError(f"缺少前端产物: {settings.frontend_dir}")
    datas = [(str(settings.frontend_dir), "web"), (str(settings.config_path), ".")]
    if settings.resource_source_dir.is_dir():
        datas.append((str(settings.resource_source_dir), "resources"))
    hidden = list(settings.python.modules)

    if system == "Linux":
        executable = f"""exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name={settings.project.name!r}, debug=False, console={console!r}, icon={str(icon)!r},
)
"""
        bundle = ""
    else:
        executable = f"""exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name={settings.project.name!r}, debug=False, console={console!r}, icon={str(icon)!r},
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name={settings.project.name!r})
"""
        bundle = ""
        if system == "Darwin":
            bundle = f"""app = BUNDLE(
    coll, name={str(settings.project.name + '.app')!r}, icon={str(icon)!r},
    bundle_identifier={settings.app_id!r}, version={settings.project.version!r},
)
"""
    spec_path.write_text(
        f"""# -*- mode: python ; coding: utf-8 -*-
a = Analysis([{str(entry)!r}], pathex=[{str(root)!r}], binaries=[], datas={datas!r},
    hiddenimports={hidden!r}, hookspath=[], hooksconfig={{}}, runtime_hooks=[],
    excludes=['pygments.formatters.img'], noarchive=False)
pyz = PYZ(a.pure)
{executable}
{bundle}
""",
        encoding="utf-8",
    )
    return spec_path
''')

write("pkg/__init__.py", HP, 'from .spec import create_entry, create_spec\n\n__all__ = ["create_entry", "create_spec"]\n')
print("vendoring pass 2 done")
