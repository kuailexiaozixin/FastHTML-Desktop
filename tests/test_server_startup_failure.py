"""0.2.26 — start_background must report the server thread's own failure.

Before 0.2.26, start_background polled the health URL for `deadline_ticks`
and then raised "本地服务未能在 ... 就绪". When the port is ALREADY IN USE,
uvicorn dies in its daemon thread immediately with OSError (EADDRINUSE), its
traceback is lost, and the user waits the full 15 s to be told something
unrelated — no hint that the port is occupied. Electron's equivalent reports
"address already in use" directly.

0.2.26 captures the server thread's exception and raises it (with a
"端口可能已被占用" hint) as soon as the thread has died.

Each test is a mutation check: revert the 0.2.26 fix in server.py and this
file goes red.
"""
from __future__ import annotations

import sys
import types

import pytest

from fasthtml_desktop import server


def _fake_uvicorn(monkeypatch, behaviour):
    """Install a fake uvicorn module with the requested run() behaviour."""
    mod = types.ModuleType("uvicorn")

    def run(app, *, host, port, reload=False):
        behaviour(port)

    mod.run = run
    monkeypatch.setitem(sys.modules, "uvicorn", mod)


def test_port_in_use_reports_the_real_cause(monkeypatch):
    """A dead server thread must raise immediately with its own error."""
    def _bind_fail(port):
        raise OSError(10048, " normalmente only one usage of each socket address")

    _fake_uvicorn(monkeypatch, _bind_fail)

    # A health probe that never succeeds (nothing is listening).
    monkeypatch.setattr(
        server.urllib.request, "urlopen",
        lambda *a, **k: (_ for _ in ()).throw(OSError("refused")),
    )
    with pytest.raises(RuntimeError) as exc:
        server.start_background(object(), port=5173,
                                health_url="http://127.0.0.1:5173/__forge/health",
                                deadline_ticks=4)
    msg = str(exc.value)
    assert "端口" in msg, msg
    assert "10048" in msg or "socket" in msg, msg


def test_port_in_use_fails_fast(monkeypatch):
    """It must NOT wait the whole deadline — the thread is already dead."""
    def _bind_fail(port):
        raise OSError(98, "Address already in use")

    _fake_uvicorn(monkeypatch, _bind_fail)
    monkeypatch.setattr(
        server.urllib.request, "urlopen",
        lambda *a, **k: (_ for _ in ()).throw(OSError("refused")),
    )
    import time
    t0 = time.monotonic()
    with pytest.raises(RuntimeError):
        server.start_background(object(), port=5173,
                                health_url="http://127.0.0.1:5173/__forge/health",
                                deadline_ticks=80)   # ~20 s of blind polling before
    elapsed = time.monotonic() - t0
    assert elapsed < 5, f"should fail fast, took {elapsed:.1f}s"


def test_healthy_server_still_returns_thread(monkeypatch):
    """A normal startup still returns the thread (regression)."""
    _fake_uvicorn(monkeypatch, lambda port: None)

    class _Resp:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    monkeypatch.setattr(server.urllib.request, "urlopen", lambda *a, **k: _Resp())
    thread = server.start_background(object(), port=5173,
                                     health_url="http://127.0.0.1:5173/__forge/health",
                                     deadline_ticks=4)
    assert thread.name == "forge-server"


def test_never_ready_and_thread_alive_keeps_old_message(monkeypatch):
    """A slow-but-alive server still gets the readiness message (regression)."""
    import threading as _th
    gate = _th.Event()
    monkeypatch.setattr(gate, "wait", lambda *_: None)

    def _slow_server(port):
        # Never answers the health probe, but stays alive.
        import time as _t
        _t.sleep(30)

    _fake_uvicorn(monkeypatch, _slow_server)
    monkeypatch.setattr(
        server.urllib.request, "urlopen",
        lambda *a, **k: (_ for _ in ()).throw(OSError("refused")),
    )
    with pytest.raises(RuntimeError, match="未能"):
        server.start_background(object(), port=5173,
                                health_url="http://127.0.0.1:5173/__forge/health",
                                deadline_ticks=2)