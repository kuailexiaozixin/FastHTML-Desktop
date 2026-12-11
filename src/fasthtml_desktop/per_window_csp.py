"""Per-window CSP policies (0.2.51 deepening; Tauri per-capability CSP).

0.2.48 shipped ONE Content-Security-Policy for every page the app serves.
Tauri's capability model is finer: a capability can grant a *different*
policy per window (an untrusted secondary window gets a stricter one than the
primary). This module adds the registry that makes that possible while keeping
0.2.48's single-policy behaviour as the default.

The registry maps a **window label** (the same labels as
:class:`fasthtml_desktop.windows.WindowRegistry`) to a policy string:

    csp.register("main", build_csp(origin))
    csp.register("webview-2", build_csp(origin, ["img-src 'none'"]))

Resolving a label that has no entry falls back to the **default** policy, so a
window opened without a policy still gets the 0.2.48 default rather than no
header at all.
"""
from __future__ import annotations

import threading
from typing import Any, Iterable, Optional

#: The label whose policy applies when no specific one is registered — the
#: primary window, i.e. the whole app's default policy.
DEFAULT_LABEL = "main"


class CspRegistry:
    """A thread-safe label → CSP-policy registry.

    The registry stores **strings** (already-built policies), not builders, so
    the middleware never has to import the directive table at request time and
    a test can pin a literal policy without the builder.
    """

    def __init__(self, default: str) -> None:
        if not isinstance(default, str) or not default.strip():
            raise ValueError("默认 CSP 不能为空")
        self._default = default
        self._lock = threading.RLock()
        self._policies: dict[str, str] = {}

    @property
    def default(self) -> str:
        """The fallback policy (the 0.2.48 default unless overridden)."""
        return self._default

    def register(self, label: str, policy: str) -> None:
        """Register *policy* for *label*.

        A blank label is refused: it would read as "the default" in every
        lookup path and silently override nothing (0.2.31's unknown-key
        discipline applied to a value).
        """
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"CSP label 必须是非空字符串，得到 {label!r}")
        if not isinstance(policy, str) or not policy.strip():
            raise ValueError(f"CSP 策略不能为空: {label!r}")
        label = label.strip()
        with self._lock:
            self._policies[label] = policy

    def set_default(self, policy: str) -> None:
        """Replace the fallback policy (the whole-app default)."""
        if not isinstance(policy, str) or not policy.strip():
            raise ValueError("默认 CSP 不能为空")
        self._default = policy

    def unregister(self, label: str) -> bool:
        with self._lock:
            return self._policies.pop(label.strip(), None) is not None

    def labels(self) -> list[str]:
        with self._lock:
            return list(self._policies)

    def __len__(self) -> int:
        with self._lock:
            return len(self._policies)

    def resolve(self, label: Optional[str] = None) -> str:
        """Return the policy for *label*, or the default when ``None``/empty/unknown.

        An unknown label MUST NOT fall through to "no CSP": the 0.2.48 posture
        is that every served page carries a policy, so an unconfigured window
        inherits the default.
        """
        if not label:
            return self._default
        with self._lock:
            return self._policies.get(str(label).strip(), self._default)


def csp_middleware(
    app: Any,
    *,
    origin: str,
    registry: Optional[CspRegistry] = None,
    extra_directives: Optional[Iterable[str]] = None,
) -> Any:
    """Wrap *app* and stamp the per-window policy on 2xx responses.

    Kept as the function form for plain ASGI callables (the Starlette path goes
    through :class:`CSPMiddleware`). *registry* decides which label's policy
    applies; without one, every response carries ``build_csp(origin)`` — the
    0.2.48 behaviour.
    """
    from .csp import build_csp

    fallback = build_csp(origin, extra_directories) if registry is None \
        else registry.default
    reg = registry

    async def middleware(scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await app(scope, receive, send)
            return

        label = scope.get("path") or ""
        policy = reg.resolve(label) if reg is not None else fallback

        async def send_with_csp(message: dict) -> None:
            if message["type"] == "http.response.start":
                status = message.get("status", 500)
                if 200 <= status < 300:
                    headers = list(message.get("headers", []))
                    headers.append(
                        (b"content-security-policy", policy.encode("latin-1"))
                    )
                    message["headers"] = headers
            await send(message)

        await app(scope, receive, send_with_csp)

    middleware.__wrapped__ = app  # type: ignore[attr-defined]
    return middleware