"""Prove-It: ApplicationUpdater must be wired into Bridge RPCs (like PPX),
not left as orphan code. applicationUpdate.check/download/cancel must exist
and delegate to the updater.
"""
import pytest

from fasthtml_desktop.application import Application
from fasthtml_desktop.settings import Settings


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Demo"\nslug="demo"\nversion="1.0.0"\nidentifier="com.x.demo"\n'
        'developer="D"\nformat=6\nwindowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1.0"\njavascriptApi="1.0"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Application(Settings.load(p))


def test_application_updater_rpcs_registered(app):
    names = app.bridge._methods
    for rpc in ("applicationUpdate.check", "applicationUpdate.download", "applicationUpdate.cancel"):
        assert rpc in names, f"{rpc} not registered"


def test_application_updater_wired(app):
    assert app.application_updater is not None


def test_check_disabled_returns_code_1(app):
    # forge.toml has no [applicationUpdate] -> enabled defaults True but no URL -> code -1
    out = app.bridge.call("applicationUpdate.check")
    assert out["ok"] is True
    assert out["data"]["code"] in (1, -1)


def test_cancel_returns_true(app):
    assert app.bridge.call("applicationUpdate.cancel")["data"] is True
