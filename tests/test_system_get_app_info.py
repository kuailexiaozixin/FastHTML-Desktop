"""0.2.93 — system.getAppInfo reports the live runtime shape.

get_app_info historically returned only identity (name/version/
frameworkVersion). This round adds three additive keys — windows (count),
windowLabels (primary first), plugins (registered third-party namespaces) —
without touching the historical keys.

Each test is a mutation check: revert the 0.2.93 change and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import SqlitePlugin
from fasthtml_desktop.services.system import SystemService
from fasthtml_desktop.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="GI"\nslug="git2"\nversion="2.3.4"\n'
        'identifier="com.x.git2"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakeWindow:
    width, height, x, y = 800, 600, 0, 0
    on_top = False


# --- historical keys preserved -------------------------------------------------------

def test_historical_keys_unchanged(settings):
    app = Application(settings)
    info = app.system.get_app_info()
    assert info["name"] == "GI"
    assert info["version"] == "2.3.4"
    assert info["frameworkVersion"] == settings.framework.python


# --- standalone service (no registry, no provider) --------------------------------------

def test_no_window_reports_zero(settings):
    svc = SystemService(settings, lambda: None)
    info = svc.get_app_info()
    assert info["windows"] == 0 and info["windowLabels"] == [], info
    assert info["plugins"] == [], info


def test_window_present_without_registry(settings):
    svc = SystemService(settings, lambda: _FakeWindow())
    info = svc.get_app_info()
    assert info["windows"] == 1 and info["windowLabels"] == ["main"], info
    assert info["plugins"] == [], info    # no provider wired standalone


def test_raising_plugins_provider_degrades_to_empty(settings):
    svc = SystemService(settings, lambda: _FakeWindow())
    svc.set_plugins_provider(lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    assert svc.get_app_info()["plugins"] == []


def test_plugins_provider_is_used_when_wired(settings):
    svc = SystemService(settings, lambda: _FakeWindow())
    svc.set_plugins_provider(lambda: ["sql", "tray"])
    assert svc.get_app_info()["plugins"] == ["sql", "tray"]


# --- Application wiring -------------------------------------------------------------------

def test_application_reports_registered_plugins(settings):
    app = Application(settings, plugins=[SqlitePlugin()])
    info = app.bridge.call("system.getAppInfo")["data"]
    assert info["plugins"] == ["sql"], info


def test_application_reports_window_count_and_labels(settings):
    app = Application(settings)
    app.window = _FakeWindow()                     # primary "main"
    app.open_window(_FakeWindow(), label="aux")
    info = app.bridge.call("system.getAppInfo")["data"]
    assert info["windows"] == 2, info
    assert info["windowLabels"] == ["main", "aux"], info


def test_primary_label_is_reported_first_even_when_registered_later(settings):
    """Primary-first ordering is enforced, not insertion order."""
    app = Application(settings)
    app.open_window(_FakeWindow(), label="aux")    # first added -> primary for now
    app.window = _FakeWindow()                     # setter promotes "main" to primary
    info = app.bridge.call("system.getAppInfo")["data"]
    assert info["windowLabels"][0] == "main", info
    assert set(info["windowLabels"]) == {"main", "aux"}
    assert info["windows"] == 2