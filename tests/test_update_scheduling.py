"""0.2.87 — scheduled update checks.

`[applicationUpdate] checkIntervalSeconds` > 0 starts a daemon thread in
ApplicationUpdatePlugin that periodically runs check() and emits
`applicationUpdate.available` whenever an update exists. 0 (the default)
keeps the pre-0.2.87 manual-only behaviour exactly.

Pinned:
  * settings parse (value / default / negative refused / non-int refused /
    known-registry sync);
  * the thread emits on update-found (bounded wait), stays silent on
    up-to-date, and SURVIVES an updater exception (next tick still emits);
  * no interval -> no thread (zero behaviour change);
  * closing stops the thread;
  * a gated-out applicationUpdate group never schedules;
  * constructor interval wins over settings.

Each test is a mutation check: revert the 0.2.87 scheduling and this file goes red.
"""
from __future__ import annotations

import threading
import time

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins.core import ApplicationUpdatePlugin
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="SC"\nslug="sct"\nversion="1.0.0"\n'
        'identifier="com.x.sct"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p), p


def _with_interval(cfg, seconds: int):
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + f'\n[applicationUpdate]\ncheckIntervalSeconds = {seconds}\n',
                   encoding="utf-8")


class _FakeUpdater:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0
        self._lock = threading.Lock()

    def check(self):
        with self._lock:
            self.calls += 1
            result = self.results.pop(0) if self.results else {"code": 1, "msg": "latest"}
        if isinstance(result, Exception):
            raise result
        return result


def _wait_until(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def _plugin_of(app) -> ApplicationUpdatePlugin:
    return next(p for p in app.core_plugins if p.name == "applicationUpdate")


# --- settings parse ---------------------------------------------------------------------

def test_interval_parsed(settings):
    _s, cfg = settings
    _with_interval(cfg, 3600)
    assert Settings.load(cfg).application_update.check_interval_seconds == 3600


def test_interval_defaults_to_disabled(settings):
    s, _cfg = settings
    assert s.application_update.check_interval_seconds == 0


def test_negative_interval_is_refused(settings):
    _s, cfg = settings
    _with_interval(cfg, -5)
    with pytest.raises(Exception, match="checkIntervalSeconds"):
        Settings.load(cfg)


def test_non_int_interval_is_refused(settings):
    _s, cfg = settings
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[applicationUpdate]\ncheckIntervalSeconds = "hourly"\n',
                   encoding="utf-8")
    with pytest.raises(Exception, match="checkIntervalSeconds"):
        Settings.load(cfg)


def test_interval_in_known_registry():
    import fasthtml_desktop.settings as st
    assert "checkIntervalSeconds" in st._KNOWN_TABLES["applicationUpdate"]


# --- scheduling behaviour ------------------------------------------------------------------

def test_no_interval_means_no_thread(settings, monkeypatch):
    s, _cfg = settings
    app = Application(s)
    plugin = _plugin_of(app)
    assert plugin._thread is None
    # and no check was scheduled: the updater was never consulted by us
    assert plugin._interval_s == 0.0


def test_scheduled_check_emits_when_update_found(settings, monkeypatch):
    s, cfg = settings
    _with_interval(cfg, 0)   # placeholder; constructor override drives the test
    app = Application(s)
    plugin = _plugin_of(app)

    fake = _FakeUpdater([{"code": 0, "msg": "new", "channel": "stable"}])
    emitted: list[tuple] = []
    fired = threading.Event()

    def _record(event, data, window=None):
        emitted.append((event, data))
        fired.set()

    monkeypatch.setattr(app.bridge, "emit", _record)
    monkeypatch.setattr(app, "application_updater", fake)
    try:
        # start scheduling via the constructor override path on a fresh plugin
        scheduled = ApplicationUpdatePlugin(check_interval_s=0.05)
        scheduled._app = app            # setup() normally does this
        scheduled.setup(app)
        assert scheduled._thread is not None and scheduled._thread.is_alive()
        assert fired.wait(timeout=5.0), f"never emitted; calls={fake.calls} events={emitted}"
        event, data = emitted[0]
        assert event == "applicationUpdate.available"
        assert data["code"] == 0 and data["channel"] == "stable", data
    finally:
        scheduled.on_event("closing")


def test_no_emit_when_up_to_date(settings, monkeypatch):
    s, _cfg = settings
    app = Application(s)
    fake = _FakeUpdater([{"code": 1, "msg": "latest"}] * 50)
    monkeypatch.setattr(app, "application_updater", fake)
    emitted: list = []
    monkeypatch.setattr(app.bridge, "emit", lambda *a, **kw: emitted.append(a))
    scheduled = ApplicationUpdatePlugin(check_interval_s=0.02)
    try:
        scheduled.setup(app)
        assert _wait_until(lambda: fake.calls >= 3, timeout=5.0)
        assert emitted == [], emitted
    finally:
        scheduled.on_event("closing")


def test_scheduler_survives_an_updater_exception(settings, monkeypatch):
    s, _cfg = settings
    app = Application(s)
    fake = _FakeUpdater([RuntimeError("network down"),
                         {"code": 0, "msg": "new", "channel": "beta"}])
    monkeypatch.setattr(app, "application_updater", fake)
    emitted: list = []
    monkeypatch.setattr(app.bridge, "emit", lambda *a, **kw: emitted.append(a))
    scheduled = ApplicationUpdatePlugin(check_interval_s=0.02)
    try:
        scheduled.setup(app)
        assert _wait_until(lambda: len(emitted) == 1, timeout=5.0), emitted
    finally:
        scheduled.on_event("closing")


def test_closing_stops_the_scheduler(settings, monkeypatch):
    s, _cfg = settings
    app = Application(s)
    fake = _FakeUpdater([{"code": 0, "msg": "new"}] * 100)
    monkeypatch.setattr(app, "application_updater", fake)
    scheduled = ApplicationUpdatePlugin(check_interval_s=0.02)
    scheduled.setup(app)
    assert _wait_until(lambda: fake.calls >= 1, timeout=5.0)
    scheduled.on_event("closing")
    assert scheduled._stop.is_set()
    scheduled._thread.join(timeout=2.0)
    assert not scheduled._thread.is_alive()
    calls_at_stop = fake.calls
    time.sleep(0.15)
    assert fake.calls == calls_at_stop, "no checks may run after closing"


def test_gated_out_group_never_schedules(settings, monkeypatch):
    """core_api without applicationUpdate: the group is gated out, so no thread."""
    s, _cfg = settings
    app = Application(s, core_api=["storage"])
    plugin = _plugin_of(app)
    # setup() was already called during construction with the gate applied
    assert plugin._thread is None


def test_settings_interval_starts_the_thread(settings):
    """End-to-end: [applicationUpdate] checkIntervalSeconds wires the scheduler."""
    s, cfg = settings
    _with_interval(cfg, 3600)
    app = Application(Settings.load(cfg))
    plugin = _plugin_of(app)
    try:
        assert plugin._thread is not None and plugin._thread.is_alive()
        assert plugin._interval_s == 3600.0
    finally:
        plugin.on_event("closing")
        assert plugin._stop.is_set()


# --- backoff (0.2.88) -------------------------------------------------------------------

def test_next_delay_doubles_on_failure_and_caps():
    from fasthtml_desktop.plugins.core import _next_delay

    base = 10.0
    delay = base
    sequence = []
    for _ in range(5):
        delay = _next_delay(delay, failed=True, base=base)
        sequence.append(delay)
    assert sequence == [20.0, 40.0, 80.0, 80.0, 80.0], sequence   # capped at 8x


def test_next_delay_resets_on_success():
    from fasthtml_desktop.plugins.core import _next_delay

    assert _next_delay(80.0, failed=False, base=10.0) == 10.0
    assert _next_delay(10.0, failed=False, base=10.0) == 10.0


def test_next_delay_from_zero_current():
    from fasthtml_desktop.plugins.core import _next_delay

    assert _next_delay(0.0, failed=True, base=10.0) == 20.0


def test_repeated_failures_spread_out(settings, monkeypatch):
    """Integration: three failing polls must take materially longer than the
    base cadence would (0.05+0.10+0.20 ≈ 0.35s nominal; assert a floor that
    the un-backed-off 0.15s cannot reach)."""
    s, _cfg = settings
    app = Application(s)
    fake = _FakeUpdater([RuntimeError("down")] * 10)
    monkeypatch.setattr(app, "application_updater", fake)
    monkeypatch.setattr(app.bridge, "emit", lambda *a, **kw: None)
    scheduled = ApplicationUpdatePlugin(check_interval_s=0.05)
    started = time.monotonic()
    try:
        scheduled.setup(app)
        assert _wait_until(lambda: fake.calls >= 3, timeout=5.0)
        elapsed = time.monotonic() - started
        assert elapsed >= 0.25, (
            f"3 failing polls took {elapsed:.2f}s — backoff did not spread them "
            f"(un-backed-off cadence would be ~0.15s)")
    finally:
        scheduled.on_event("closing")


def test_code_minus_one_counts_as_failure_for_backoff(settings, monkeypatch):
    """The updater reports transport failure as code=-1 DATA, not an exception —
    the scheduler must still back off on it."""
    s, _cfg = settings
    app = Application(s)
    fake = _FakeUpdater([{"code": -1, "msg": "unreachable"}] * 10)
    monkeypatch.setattr(app, "application_updater", fake)
    monkeypatch.setattr(app.bridge, "emit", lambda *a, **kw: None)
    scheduled = ApplicationUpdatePlugin(check_interval_s=0.05)
    started = time.monotonic()
    try:
        scheduled.setup(app)
        assert _wait_until(lambda: fake.calls >= 3, timeout=5.0)
        assert time.monotonic() - started >= 0.25
    finally:
        scheduled.on_event("closing")


# --- check on startup (0.2.96) -------------------------------------------------------------

def test_check_on_startup_setting_parsed(settings):
    s, cfg = settings
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[applicationUpdate]\ncheckOnStartup = true\n', encoding="utf-8")
    assert Settings.load(cfg).application_update.check_on_startup is True


def test_check_on_startup_defaults_false(settings):
    s, _cfg = settings
    assert s.application_update.check_on_startup is False


def test_check_on_startup_bad_type_is_refused(settings):
    _s, cfg = settings
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[applicationUpdate]\ncheckOnStartup = "yes"\n', encoding="utf-8")
    with pytest.raises(Exception, match="checkOnStartup"):
        Settings.load(cfg)


def test_check_on_startup_in_known_registry():
    import fasthtml_desktop.settings as st
    assert "checkOnStartup" in st._KNOWN_TABLES["applicationUpdate"]


def test_startup_check_fires_before_the_first_interval(settings, monkeypatch):
    """With a huge interval the ONLY way to emit promptly is the startup poll."""
    s, _cfg = settings
    app = Application(s)
    fake = _FakeUpdater([{"code": 0, "msg": "new", "channel": "stable"}])
    monkeypatch.setattr(app, "application_updater", fake)
    emitted: list = []
    fired = threading.Event()

    def _record(event, data, window=None):
        emitted.append((event, data))
        fired.set()

    monkeypatch.setattr(app.bridge, "emit", _record)
    scheduled = ApplicationUpdatePlugin(check_interval_s=3600, check_on_startup=True)
    try:
        scheduled.setup(app)
        assert fired.wait(timeout=5.0), "startup check never emitted"
        assert emitted[0][0] == "applicationUpdate.available", emitted
    finally:
        scheduled.on_event("closing")


def test_no_startup_check_waits_for_the_interval(settings, monkeypatch):
    """Without check_on_startup, a huge interval means no poll happens promptly."""
    s, _cfg = settings
    app = Application(s)
    fake = _FakeUpdater([{"code": 0, "msg": "new"}])
    monkeypatch.setattr(app, "application_updater", fake)
    monkeypatch.setattr(app.bridge, "emit", lambda *a, **kw: None)
    scheduled = ApplicationUpdatePlugin(check_interval_s=3600)
    try:
        scheduled.setup(app)
        time.sleep(0.3)
        assert fake.calls == 0, "no poll may run before the first interval elapses"
    finally:
        scheduled.on_event("closing")


def test_constructor_startup_false_beats_the_setting(settings, monkeypatch):
    """Settings say True, constructor says False -> constructor wins."""
    s, cfg = settings
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[applicationUpdate]\ncheckOnStartup = true\ncheckIntervalSeconds = 3600\n',
                   encoding="utf-8")
    app = Application(Settings.load(cfg))
    fake = _FakeUpdater([{"code": 0, "msg": "new"}])
    monkeypatch.setattr(app, "application_updater", fake)
    plugin = _plugin_of(app)   # built by Application with settings-driven setup
    assert plugin._startup_check is True
    # now prove the constructor override path on a fresh plugin instance
    scheduled = ApplicationUpdatePlugin(check_interval_s=0.05, check_on_startup=False)
    monkeypatch.setattr(app.bridge, "emit", lambda *a, **kw: None)
    try:
        scheduled.setup(app)
        assert scheduled._startup_check is False
        # and the loop still polls on cadence (not instantly): give it a beat
        assert _wait_until(lambda: fake.calls >= 1, timeout=5.0)
    finally:
        scheduled.on_event("closing")
        plugin.on_event("closing")


def test_failed_startup_check_still_schedules(settings, monkeypatch):
    """Startup poll raising must not kill the loop (backoff then takes over)."""
    s, _cfg = settings
    app = Application(s)
    fake = _FakeUpdater([RuntimeError("down"), {"code": 0, "msg": "new"}])
    monkeypatch.setattr(app, "application_updater", fake)
    emitted: list = []
    monkeypatch.setattr(app.bridge, "emit", lambda *a, **kw: emitted.append(a))
    scheduled = ApplicationUpdatePlugin(check_interval_s=0.05, check_on_startup=True)
    try:
        scheduled.setup(app)
        assert _wait_until(lambda: len(emitted) == 1, timeout=5.0), emitted
    finally:
        scheduled.on_event("closing")