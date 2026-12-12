"""0.2.74 — single-instance guards are plugins.

Before 0.2.74 ``Application.__init__`` hard-constructed an ``InstanceLock``
(the OS file lock). A project needing a different single-instance strategy had
to bypass the framework entirely.

InstanceGuardPlugin (``create_lock(path)``) turns the lock factory into an
ordinary plugin: FileLockGuard reproduces the historical lock; a third party
can register another strategy. Selection is ``[packaging] instanceGuard``.

Each test is a mutation check: revert the 0.2.74 change and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.instance import InstanceLock
from fasthtml_desktop.instance_guard_plugin import (
    FileLockGuard,
    InstanceGuardPlugin,
    find_instance_guard,
    iter_instance_guards,
    register_instance_guard,
)
from fasthtml_desktop.plugin import Plugin
from fasthtml_desktop.settings import Settings


@pytest.fixture(autouse=True)
def clean_guard_registry():
    import fasthtml_desktop.instance_guard_plugin as gp
    saved = list(gp._INSTANCE_GUARDS)
    gp._INSTANCE_GUARDS.clear()
    yield
    gp._INSTANCE_GUARDS.clear()
    gp._INSTANCE_GUARDS.extend(saved)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="IG"\nslug="igt"\nversion="1.0.0"\n'
        'identifier="com.x.igt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


class _FakeLock:
    def __init__(self, path):
        self.path = Path(path)
        self.acquired = False

    def acquire(self):
        self.acquired = True

    def release(self):
        self.acquired = False


class _FakeGuard(InstanceGuardPlugin):
    # name is set per-instance in make() — class attr exists for validation
    name = "fake"

    def __init__(self):
        self.created: list[Path] = []

    def create_lock(self, path):
        self.created.append(Path(path))
        return _FakeLock(path)


# --- the built-in -----------------------------------------------------------------

def test_file_lock_guard_is_the_first_registered():
    names = [p.name for p in iter_instance_guards()]
    assert names[0] == "default", names
    assert isinstance(iter_instance_guards()[0], Plugin)


def test_default_guard_creates_a_real_instance_lock(tmp_path):
    lock = FileLockGuard().create_lock(tmp_path / ".instance.lock")
    assert isinstance(lock, InstanceLock)
    assert lock.path == tmp_path / ".instance.lock"


def test_default_lock_acquires_and_releases(tmp_path):
    lock = FileLockGuard().create_lock(tmp_path / ".instance.lock")
    lock.acquire()
    try:
        # a second lock on the same path must be refused (single instance)
        other = FileLockGuard().create_lock(tmp_path / ".instance.lock")
        with pytest.raises(Exception, match="已经在运行"):
            other.acquire()
    finally:
        lock.release()


def test_find_defaults_to_the_file_lock():
    assert find_instance_guard().name == "default"
    assert find_instance_guard("").name == "default"


# --- registration -------------------------------------------------------------------

def test_third_party_guard_registers():
    fake = _FakeGuard()
    register_instance_guard(fake)
    assert find_instance_guard("fake") is fake
    assert any(p.name == "fake" for p in iter_instance_guards())


def test_duplicate_guard_registration_is_refused():
    register_instance_guard(_FakeGuard())
    with pytest.raises(ValueError, match="已注册"):
        register_instance_guard(_FakeGuard())


def test_squatting_default_is_refused():
    class Squat(InstanceGuardPlugin):
        name = "default"

        def create_lock(self, path):
            return _FakeLock(path)

    with pytest.raises(ValueError, match="内置"):
        register_instance_guard(Squat())


def test_a_guard_without_create_lock_is_refused_at_call_time():
    class Bare(InstanceGuardPlugin):
        name = "bare"

    register_instance_guard(Bare())   # base method exists -> registration ok
    with pytest.raises(NotImplementedError, match="create_lock"):
        find_instance_guard("bare").create_lock(Path("/tmp/x.lock"))


def test_unknown_guard_lists_available():
    with pytest.raises(ValueError) as exc:
        find_instance_guard("mutex")
    assert "default" in str(exc.value), exc.value


# --- Application wiring -----------------------------------------------------------------

def test_application_uses_the_default_guard(settings):
    app = Application(settings)
    assert isinstance(app.instance_lock, InstanceLock)
    assert app.instance_lock.path.name == ".instance.lock"


def test_application_uses_the_selected_guard(settings, tmp_path):
    cfg = tmp_path / "forge.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[packaging]\ninstanceGuard = "fake"\n', encoding="utf-8")
    s2 = Settings.load(cfg)
    fake = _FakeGuard()
    register_instance_guard(fake)
    app = Application(s2)
    assert isinstance(app.instance_lock, _FakeLock)
    assert fake.created == [s2.app_data_dir / ".instance.lock"]


def test_unknown_guard_name_fails_construction_listing_available(settings, tmp_path):
    cfg = tmp_path / "forge.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8")
                   + '\n[packaging]\ninstanceGuard = "mutex"\n', encoding="utf-8")
    s2 = Settings.load(cfg)
    with pytest.raises(ValueError, match="mutex") as exc:
        Application(s2)
    assert "default" in str(exc.value), exc.value


# --- settings parse ---------------------------------------------------------------------

def test_instance_guard_parsed_from_config(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="IG"\nslug="igt"\nversion="1.0.0"\n'
        'identifier="com.x.igt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[packaging]\ninstanceGuard="fake"\n',
        encoding="utf-8",
    )
    assert Settings.load(p).packaging.instance_guard == "fake"


def test_instance_guard_must_be_a_string(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="IG"\nslug="igt"\nversion="1.0.0"\n'
        'identifier="com.x.igt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[packaging]\ninstanceGuard=42\n',
        encoding="utf-8",
    )
    from fasthtml_desktop.settings import SettingsError
    with pytest.raises(SettingsError, match="instanceGuard"):
        Settings.load(p)


def test_instance_guard_defaults_to_empty(settings):
    assert settings.packaging.instance_guard == ""


def test_instance_guard_in_known_registry():
    import fasthtml_desktop.settings as st
    assert "instanceGuard" in st._KNOWN_TABLES["packaging"]


def test_guard_plugin_is_a_plugin_subclass():
    assert issubclass(FileLockGuard, Plugin)
    assert issubclass(InstanceGuardPlugin, Plugin)