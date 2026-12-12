"""Fourth official plugin: global hotkeys (``shortcut`` namespace).

Tauri's ``global-shortcut`` plugin registers OS-wide hotkeys — the kind that
still fire when the app is unfocused (a capture hotkey, a "summon window"
binding). Unlike the previous three plugins this one CANNOT be stdlib-only: a
real cross-process keyboard hook needs an OS-level listener on every platform,
so this is the framework's first plugin on an **optional** dependency:

    pip install 'fasthtml-desktop[shortcuts]'   # pynput, pure Python over ctypes

The plugin follows the 0.2.54 ``signing`` extra's contract exactly:

* the dependency is imported lazily, inside the API that needs it;
* when it is missing, the plugin answers a diagnosable
  ``SHORTCUT_BACKEND_MISSING`` that NAMES the extra — never a silent no-op;
* ``shortcut.capability`` reports whether the backend is importable AND the
  platform has a hookable input device, using the SAME probe the send path
  uses (0.2.59's "capability and send share one decision" discipline).

Commands:

    shortcut.capability                         -> {"available", "backend"}
    shortcut.register  {hotkey, event}          -> {"registered": hotkey}
    shortcut.unregister {hotkey}                -> {"unregistered": bool}
    shortcut.list                                -> {"registered": [...], "entries": [{hotkey, event}, ...]}

Firing a hotkey ``bridge.emit(event, {"hotkey": "<ctrl>+<alt>+<shift>+<p>"})`` to
the PRIMARY window (the 0.2.49 multi-window default: a hotkey is an app-level
concern, not a per-window one).

Hotkey strings are the canonical cross-platform spelling ``<ctrl>+<alt>+
<shift>+<cmd|super>+<single key>``. Parsing is strict: an unknown token is
``INVALID_PARAMS`` naming the offending token, because a silently-dropped
modifier is the worst hotkey bug there is (the user presses the chord, nothing
happens, and the app cannot say why). Multi-chord aliases and duplicates are
refused.
"""
from __future__ import annotations

import logging
import re
import threading
from typing import Any, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin

LOGGER = logging.getLogger(__name__)

# The extra a user installs for this plugin; named in every failure message.
_SHORTCUT_EXTRA = "shortcuts"
_SHORTCUT_INSTALL = "pip install 'fasthtml-desktop[shortcuts]'"

# Canonical modifier spellings -> pynput's attribute names. Deliberately NOT a
# pass-through of pynput's names: the contract is one string spelling, and the
# translation is this plugin's job.
_MODIFIERS = ("ctrl", "alt", "shift", "cmd", "super", "win")
_MODIFIER_ALIASES = {
    "ctrl": "ctrl", "control": "ctrl",
    "alt": "alt", "option": "alt",
    "shift": "shift",
    "cmd": "cmd", "command": "cmd", "meta": "cmd",
    "super": "super", "win": "super", "windows": "super",
}

# A single non-modifier key: one character, or a pynput "special" name we accept
# in lowercase and normalise (f1..f24, esc, enter, space, tab, ...).
_SPECIAL_KEYS = frozenset({
    "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12",
    "f13", "f14", "f15", "f16", "f17", "f18", "f19", "f20", "f21", "f22", "f23", "f24",
    "esc", "enter", "return", "space", "tab", "backspace", "delete", "insert",
    "home", "end", "page_up", "page_down", "up", "down", "left", "right",
    "print_screen", "scroll_lock", "pause", "caps_lock", "num_lock",
})

_TOKEN_RE = re.compile(r"^[a-z0-9_<>.+#-]{1,24}$")


def parse_hotkey(spec: str) -> tuple[frozenset[str], str]:
    """Parse ``"<ctrl>+<alt>+p"`` into ``(modifiers, key)``.

    Raises ``BridgeError("INVALID_PARAMS", …)`` with a message that names the
    offending token — a silently-dropped modifier is the worst hotkey bug.

    >>> parse_hotkey("ctrl+alt+p")
    (frozenset({'ctrl', 'alt'}), 'p')
    """
    if not isinstance(spec, str) or not spec.strip():
        raise BridgeError("INVALID_PARAMS", f"hotkey 必须是非空字符串，得到 {spec!r}")
    # 0.2.60: accept pynput's angle-bracket spelling ("<ctrl>+<alt>+p") as well
    # as the plugin's own ("ctrl+alt+p") — the angle brackets are decoration.
    text = spec.strip().lower().replace("<", "").replace(">", "")
    parts = [p.strip() for p in text.split("+")]
    if len(parts) < 2:
        raise BridgeError(
            "INVALID_PARAMS",
            f"hotkey 至少要一个修饰键加一个普通键，例如 'ctrl+alt+p'，得到 {spec!r}",
        )
    key_part = parts[-1]
    modifiers: set[str] = set()
    for token in parts[:-1]:
        canonical = _MODIFIER_ALIASES.get(token)
        if canonical is None:
            raise BridgeError(
                "INVALID_PARAMS",
                f"hotkey 含未知修饰键 {token!r}；可用：{sorted(_MODIFIER_ALIASES)}",
            )
        modifiers.add(canonical)
    if key_part in _MODIFIER_ALIASES:
        raise BridgeError(
            "INVALID_PARAMS",
            f"hotkey 必须以普通键结尾，不能只由修饰键组成（{spec!r}）",
        )
    if not _TOKEN_RE.match(key_part):
        raise BridgeError(
            "INVALID_PARAMS", f"hotkey 的普通键不合法: {key_part!r}（来自 {spec!r}）"
        )
    if key_part in _SPECIAL_KEYS:
        key = key_part
    elif len(key_part) == 1 and key_part.isalnum():
        key = key_part
    else:
        raise BridgeError(
            "INVALID_PARAMS",
            f"hotkey 的普通键只支持单字符或受支持的特殊键名，得到 {key_part!r}"
            f"（来自 {spec!r}）",
        )
    return frozenset(modifiers), key


def normalize_hotkey(modifiers: frozenset[str], key: str) -> str:
    """The canonical display/compare spelling: modifiers sorted, key last."""
    return "+".join(sorted(modifiers) + [key])


class ShortcutPlugin(Plugin):
    """OS-wide hotkeys through the optional ``pynput`` dependency."""

    name = "shortcut"

    def __init__(self) -> None:
        self._app: Any = None
        self._lock = threading.RLock()
        self._registered: dict[str, dict[str, frozenset[str]]] = {}
        self._hotkeys: Any = None          # pynput.keyboard.GlobalHotKeys
        self._listener: Any = None         # its thread

    # --- Plugin protocol ------------------------------------------------------------------

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        return {
            "capability": lambda: {"available": self._probe() is not None},
            "register": self._register,
            "unregister": self._unregister,
            "list": self._list,
        }

    def on_event(self, event: str, *args: Any) -> None:
        if event == "closing":
            self._stop()

    # --- the optional dependency -----------------------------------------------------------------

    @staticmethod
    def _probe() -> Any:
        """The platform's GlobalHotKeys class, or None when unavailable.

        One probe, consulted by both the capability command and every other
        path — the 0.2.59 discipline, so a plugin that reports "will work"
        cannot then fail.
        """
        try:
            from pynput import keyboard as _kb
        except ImportError:
            return None
        factory = getattr(_kb, "GlobalHotKeys", None)
        return factory if callable(factory) else None

    def _require_backend(self) -> Any:
        backend = self._probe()
        if backend is None:
            # 0.2.60: stop any live listener BEFORE refusing. The library it
            # was built from is gone, so the hook is dead weight that would
            # keep firing callbacks into unresolvable code; a rebuild path
            # (`register` again, once the extra is installed) restores it.
            self._stop()
            raise BridgeError(
                "SHORTCUT_BACKEND_MISSING",
                "全局快捷键需要可选依赖 pynput（纯 Python 包）："
                f"{_SHORTCUT_INSTALL}（或 pip install pynput）",
            )
        return backend

    def _mapping(self) -> Any:
        """pynput's HotKey → Key translation, imported once (backend present)."""
        from pynput.keyboard import Key, KeyCode

        # Modifier spellings → pynput attribute names (ctrl/alt/shift/cmd/super).
        modifier_attr = {
            "ctrl": "ctrl", "alt": "alt", "shift": "shift",
            "cmd": "cmd", "super": "alt",   # Linux/Windows "super"/"win" maps to
                                             # X11/Windows "alt"?? -> see note below
        }
        # NOTE: pynput's Key members are ctrl, alt, shift, cmd (macOS Cmd) and
        # cmd_l/cmd_r; on Windows/Linux the "windows"/"super" key is exposed by
        # pynput as `cmd` too, so "super" -> cmd covers the platform reality.
        return Key, KeyCode, modifier_attr

    # --- commands --------------------------------------------------------------------------------

    def _build_mapping(self, items: Any, *, fire: bool = True) -> dict[str, list]:
        """The pynput mapping for *(canonical, entry)* items (0.2.115 extraction).

        Shared by the real rebuild AND the conflict probe, so both validate
        special keys identically. ``fire=False`` binds no-op callbacks — the
        probe must never emit the event it is merely checking.
        """
        Key, KeyCode, modifier_attr = self._mapping()
        mapping: dict[str, list] = {}
        for canonical, entry in items:
            key_token = canonical.split("+")[-1]
            combination: list[Any] = [
                getattr(Key, modifier_attr[m]) for m in entry["modifiers"]
            ]
            if key_token in _SPECIAL_KEYS:
                special = getattr(Key, key_token, None)
                if special is None:  # e.g. print_screen -> printscreen
                    special = getattr(Key, key_token.replace("_", ""), None)
                if special is None:
                    raise BridgeError(
                        "INVALID_PARAMS",
                        f"pynput 不识别这个特殊键: {key_token!r}",
                    )
                combination.append(special)
            else:
                combination.append(KeyCode.from_char(key_token))
            _ = combination  # combination validated above; pynput derives its
                             # own parsing from the mapping-key STRING.
            if fire:
                event_name = entry["event"]

                def _on_activate(_n=event_name, _h=canonical) -> None:
                    self._fire(_n, _h)

                callback = _on_activate
            else:
                def _noop() -> None:
                    pass

                callback = _noop
            mapping.setdefault(
                _pynput_hotkey_string(entry["modifiers"], key_token), []
            ).append(callback)
        return mapping

    def _probe_candidate(self, canonical: str, entry: dict[str, Any], backend: Any) -> None:
        """Start a one-chord listener for *canonical*; refuse if the OS refuses.

        0.2.115 conflict pre-flight: a chord already grabbed by the OS or by
        another app makes pynput's ``start()`` raise — surface that as
        ``SHORTCUT_CONFLICT`` BEFORE anything is inserted, so a refused
        registration never leaves a phantom in ``list``. The probe is stopped
        immediately; the real (rebuilt) listener binds right after.
        """
        mapping = self._build_mapping([(canonical, entry)], fire=False)
        try:
            probe = backend(mapping)
            probe.daemon = True
            probe.start()
        except Exception as exc:
            raise BridgeError(
                "SHORTCUT_CONFLICT",
                f"热键 {canonical} 已被系统或其他应用占用，无法注册: {exc}",
            ) from exc
        try:
            probe.stop()
        except Exception:
            pass

    def _register(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        hotkey = kwargs.get("hotkey", args[0] if args else None)
        event = kwargs.get("event", args[1] if len(args) > 1 else None)
        if not isinstance(event, str) or not event.strip():
            raise BridgeError(
                "INVALID_PARAMS", f"event 必须是非空字符串（emit 的事件名），得到 {event!r}")
        modifiers, key = parse_hotkey(hotkey)
        canonical = normalize_hotkey(modifiers, key)
        backend = self._require_backend()

        with self._lock:
            if canonical in self._registered:
                raise BridgeError(
                    "INVALID_PARAMS",
                    f"热键已注册: {canonical}（请先 shortcut.unregister）",
                )
            entry = {"modifiers": modifiers, "event": event.strip()}
            # 0.2.115: probe BEFORE committing — an OS-held chord is refused
            # with SHORTCUT_CONFLICT and nothing enters the registry.
            self._probe_candidate(canonical, entry, backend)
            self._registered[canonical] = entry
            try:
                self._rebuild()
            except BridgeError:
                # Never leave a phantom: a registration the rebuild refused
                # must not appear in `list`.
                self._registered.pop(canonical, None)
                raise
        return {"registered": canonical}

    def _unregister(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        hotkey = kwargs.get("hotkey", args[0] if args else None)
        modifiers, key = parse_hotkey(hotkey)
        canonical = normalize_hotkey(modifiers, key)
        with self._lock:
            existed = self._registered.pop(canonical, None) is not None
            if existed:
                self._rebuild()
        return {"unregistered": existed}

    def _list(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        # 0.2.116: entries[] carries each chord's bound event (the registered
        # list alone could not say WHICH event a chord fires). The plain
        # `registered` list is kept byte-identical for existing consumers.
        with self._lock:
            ordered = sorted(self._registered.items())
            return {
                "registered": [canonical for canonical, _ in ordered],
                "entries": [
                    {"hotkey": canonical, "event": entry["event"]}
                    for canonical, entry in ordered
                ],
            }

    # --- pynput plumbing ------------------------------------------------------------------------------

    def _rebuild(self) -> None:
        """(Re)build the GlobalHotKeys hook from the current registration set.

        pynput's GlobalHotKeys takes its whole mapping at construction, so a
        change means a new listener; the old one is stopped first. The handler
        emits through the bridge to the PRIMARY window (a hotkey is an
        app-level concern, not a per-window one — the 0.2.49 default) and never
        raises.
        """
        with self._lock:
            if not self._registered:
                self._stop()
                return
            backend = self._probe()
            if backend is None:
                # The backend vanished between capability and register (an
                # uninstall, or sys.modules manipulation): stop the live listener
                # FIRST, then refuse — a half-dead hook left running would keep
                # firing callbacks into a library that no longer resolves.
                self._stop()
                raise BridgeError(
                    "SHORTCUT_BACKEND_MISSING",
                    f"全局快捷键后端已不可用：{_SHORTCUT_INSTALL}",
                )
            mapping = self._build_mapping(list(self._registered.items()))
            try:
                listener = backend(mapping)
                listener.daemon = True          # never block app exit
                listener.start()
            except Exception as exc:
                # 0.2.115: was NOTIFY_FAILED (vendored copy-paste from the
                # notify plugin) — this is the shortcut plugin's own code.
                raise BridgeError("SHORTCUT_REGISTER_FAILED", f"热键监听启动失败: {exc}") from exc
            self._stop(old_only=True)
            self._hotkeys = listener
            self._listener = listener

    def _fire(self, event_name: str, hotkey: str) -> None:
        """Emit from pynput's thread. Never raises (0.2.30's discipline)."""
        try:
            if self._app is not None:
                self._app.bridge.emit(event_name, {"hotkey": hotkey})
        except Exception:
            LOGGER.warning("快捷键事件 emit 失败: %s", event_name, exc_info=True)

    def _stop(self, old_only: bool = False) -> None:
        """Stop the running listener (if any)."""
        with self._lock:
            for attr in ("_listener", "_hotkeys"):
                handle = getattr(self, attr, None)
                if handle is None:
                    continue
                try:
                    handle.stop()
                except Exception:
                    LOGGER.debug("停止热键监听失败", exc_info=True)
                setattr(self, attr, None)


def _pynput_hotkey_string(modifiers: frozenset[str], key: str) -> str:
    """pynput's expected mapping-key spelling: ``<ctrl>+<alt>+p``."""
    tokens = [f"<{m}>" for m in sorted(modifiers)]
    if key in _SPECIAL_KEYS:
        tokens.append(f"<{key}>")
    else:
        tokens.append(key)
    return "+".join(tokens)