"""0.2.75 — application factories are plugins (the last plain-function seam).

Before 0.2.75 ``runtime.create_application`` was a plain function: sys.path
insertion, Application construction, business-module import + registration —
all welded. A project needing a different bootstrap had to reimplement
run_project wholesale.

AppFactoryPlugin (``create(settings, asgi_app=None)``) turns the factory into
an ordinary plugin: DefaultAppFactory reproduces the historical body exactly;
`runtime.create_application` delegates by `[packaging] appFactory`.

Each test is a mutation check: revert the 0.2.75 change and this file goes red.
"""
from __future__ import annotations

import sys

import pytest

from fasthtml_desktop import runtime as runtime_mod
from fasthtml_desktop.application import Application
from fasthtml_desktop.app_factory_plugin import (
    AppFactoryPlugin,
    DefaultAppFactory,
    find_app_factory,
    iter_app_factories,
    register_app_factory,
)
from fasthtml_desktop.bridge import api_method
from fasthtml_desktop.plugin import Plugin
from fasthtml_desktop.settings import Settings


@pytest.fixture(autouse=True)
def clean_factory_registry():
    import fasthtml_desktop.app_factory_plugin as fp
    saved = list(fp._APP_FACTORIES)
    fp._APP_FACTORIES.clear()
    yield
    fp._APP_FACTORIES.clear()
    fp._APP_FACTORIES.extend(saved)


def _project(tmp_path, monkeypatch, modules_toml: str = ""):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="AF"\nslug="aft"\nversion="1.0.0"\n'
        'identifier="com.x.aft"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        + modules_toml,
        encoding="utf-8",
    )
    return Settings.load(p), p


# --- the built-in -----------------------------------------------------------------

def test_default_factory_is_first_and_plugin_shaped():
    names = [p.name for p in iter_app_factories()]
    assert names[0] == "default", names
    assert issubclass(DefaultAppFactory, Plugin)
    assert find_app_factory().name == "default"
    assert find_app_factory("").name == "default"


def test_default_factory_reproduces_the_historical_body(tmp_path, monkeypatch):
    """sys.path insertion + construction + module registration, exactly as before."""
    settings, _cfg = _project(tmp_path, monkeypatch,
                              '[python]\nmodules = ["af_business"]\n')
    (tmp_path / "af_business.py").write_text(
        "from fasthtml_desktop.bridge import api_method\n"
        "\n"
        "@api_method('business.ping')\n"
        "def ping():\n"
        "    return 'pong'\n",
        encoding="utf-8",
    )
    app = DefaultAppFactory().create(settings)
    assert isinstance(app, Application)
    assert str(settings.project_root) in sys.path
    assert "business.ping" in app.bridge.methods, sorted(app.bridge.methods)
    assert app.bridge.call("business.ping")["data"] == "pong"


def test_default_factory_missing_module_is_runtime_error(tmp_path, monkeypatch):
    settings, _cfg = _project(tmp_path, monkeypatch,
                              '[python]\nmodules = ["no_such_module_xyz"]\n')
    with pytest.raises(RuntimeError, match="no_such_module_xyz"):
        DefaultAppFactory().create(settings)


# --- registration -------------------------------------------------------------------

class _FakeFactory(AppFactoryPlugin):
    name = "fake"

    def __init__(self):
        self.calls: list[tuple] = []

    def create(self, settings, asgi_app=None):
        self.calls.append((settings, asgi_app))
        return ("sentinel-app", settings, asgi_app)


def test_third_party_factory_registers():
    fake = _FakeFactory()
    register_app_factory(fake)
    assert find_app_factory("fake") is fake


def test_duplicate_factory_registration_is_refused():
    register_app_factory(_FakeFactory())
    with pytest.raises(ValueError, match="已注册"):
        register_app_factory(_FakeFactory())


def test_squatting_default_is_refused():
    class Squat(AppFactoryPlugin):
        name = "default"

        def create(self, settings, asgi_app=None):
            return None

    with pytest.raises(ValueError, match="内置"):
        register_app_factory(Squat())


def test_unknown_factory_lists_available():
    with pytest.raises(ValueError) as exc:
        find_app_factory("custom")
    assert "default" in str(exc.value), exc.value


# --- create_application delegation -----------------------------------------------------

def test_create_application_delegates_to_the_selected_factory(tmp_path, monkeypatch):
    settings, cfg = _project(tmp_path, monkeypatch)
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[packaging]\nappFactory = "fake"\n', encoding="utf-8")
    s2 = Settings.load(cfg)
    fake = _FakeFactory()
    register_app_factory(fake)
    sentinel = object()
    result = runtime_mod.create_application(s2, asgi_app=sentinel)
    assert result[0] == "sentinel-app" and result[2] is sentinel, result
    assert fake.calls[0][0] is s2


def test_create_application_defaults_to_the_real_factory(tmp_path, monkeypatch):
    # a real business module (the scaffold default "api.api" import would
    # otherwise fail — the historical behaviour).
    settings, _cfg = _project(tmp_path, monkeypatch, '[python]\nmodules = ["af_business2"]\n')
    (tmp_path / "af_business2.py").write_text(
        "from fasthtml_desktop.bridge import api_method\n"
        "\n"
        "@api_method('business.ping')\n"
        "def ping():\n"
        "    return 'pong'\n",
        encoding="utf-8",
    )
    app = runtime_mod.create_application(settings)
    assert isinstance(app, Application)
    assert app.bridge.call("business.ping")["data"] == "pong"


def test_unknown_factory_fails_create_application_listing_options(tmp_path, monkeypatch):
    settings, cfg = _project(tmp_path, monkeypatch)
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[packaging]\nappFactory = "custom"\n', encoding="utf-8")
    s2 = Settings.load(cfg)
    with pytest.raises(ValueError, match="custom") as exc:
        runtime_mod.create_application(s2)
    assert "default" in str(exc.value), exc.value


def test_factory_plugin_without_create_fails_loudly_at_call():
    class Bare(AppFactoryPlugin):
        name = "bare"

    register_app_factory(Bare())   # base method exists -> registration ok
    with pytest.raises(NotImplementedError, match="create"):
        find_app_factory("bare").create(None)


# --- settings parse ---------------------------------------------------------------------

def test_app_factory_parsed_from_config(tmp_path, monkeypatch):
    _settings, cfg = _project(tmp_path, monkeypatch)
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[packaging]\nappFactory = "fake"\n', encoding="utf-8")
    assert Settings.load(cfg).packaging.app_factory == "fake"


def test_app_factory_must_be_a_string(tmp_path, monkeypatch):
    _settings, cfg = _project(tmp_path, monkeypatch)
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[packaging]\nappFactory = 42\n', encoding="utf-8")
    from fasthtml_desktop.settings import SettingsError
    with pytest.raises(SettingsError, match="appFactory"):
        Settings.load(cfg)


def test_app_factory_defaults_to_empty(tmp_path, monkeypatch):
    settings, _cfg = _project(tmp_path, monkeypatch)
    assert settings.packaging.app_factory == ""


def test_app_factory_in_known_registry():
    import fasthtml_desktop.settings as st
    assert "appFactory" in st._KNOWN_TABLES["packaging"]