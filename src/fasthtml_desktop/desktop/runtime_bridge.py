# [vendored from kuailexiaozixin/wesktop (MIT)] Adapted for FastHTML-Desktop; MIT notice preserved.
# Source: https://github.com/kuailexiaozixin/wesktop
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
    """Poll for a build-id change whenever the window gains focus.

    ``on_change`` fires only on a genuine change. With the default
    ``initial_build_id=None`` the first successful fetch merely RECORDS the id
    (and ``check_and_reload`` likewise does not reload on it, because it has no
    previous id to compare against) — so 0.2.20 makes ``on_change`` stay silent
    for that first capture too. Firing it there would tell a caller "the build
    changed" when nothing changed, and a caller that reloads or notifies on
    it would act on a non-event. The recorded id is always advanced so the next
    focus compares correctly.

    Returns True when a focus event was found and the handler attached.
    """
    events = getattr(window, "events", None)
    if events is None:
        return False
    state = {"build_id": initial_build_id}

    def _handler(*_args):
        previous = state["build_id"]
        new_id = check_and_reload(window, version_url, previous, timeout=timeout)
        if new_id is not None and new_id != previous:
            state["build_id"] = new_id
            # 0.2.20：仅当确实存在一个先前 id 时才算「变化」——首次捕获只记录。
            if previous is not None and on_change is not None:
                on_change(new_id)

    for name in _FOCUS_EVENT_CANDIDATES:
        event = getattr(events, name, None)
        iadd = getattr(event, "__iadd__", None) if event is not None else None
        if iadd is not None:
            setattr(events, name, iadd(_handler))
            return True
    return False
