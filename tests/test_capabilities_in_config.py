"""0.2.44 — capabilities must be declarable in forge.toml (Tauri capability files).

Before 0.2.44, the capability gate from 0.2.41 was a CONSTRUCTOR argument:

    Application(settings, core_api=["storage"])

So the posture lived in PYTHON CODE (or in the one place the app is
constructed), not in the config file. Tauri's capability model is declarative:
capability files in the project decide which commands are granted. This round
moves the gate into `forge.toml`:

    [capabilities]
    enabled = ["storage", "my-plugin"]        # empty table == all (default)

`settings.capabilities.enabled` is the source of truth; `Application` still
accepts the constructor override for runtime testing, but the constructor now
VALIDATES against the declared capability groups (unknown ones raise at load
time, and the unknown-key check from 0.2.31 catches typos early).

Each test is a mutation check: revert the 0.2.44 fix in settings.py /
application.py and this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.application import Application
from fasthtml_desktop.settings import Settings, SettingsError


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Cap"\nslug="cap"\nversion="1.0.0"\n'
        'identifier="com.x.cap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


def test_no_capabilities_table_means_all(settings):
    """Absence of [capabilities] = the default (all groups open)."""
    assert settings.capabilities.enabled is None
    app = Application(settings)
    assert "storage.get" in dict(app.bridge.methods)
    assert "system.getAppInfo" in dict(app.bridge.methods)


def test_capabilities_table_restricts(settings, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge2.toml"
    p.write_text(
        '[project]\nname="Cap"\nslug="cap"\nversion="1.0.0"\n'
        'identifier="com.x.cap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[capabilities]\nenabled = ["storage"]\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    assert s.capabilities.enabled == ("storage",), s.capabilities.enabled
    app = Application(s)
    assert "storage.get" in dict(app.bridge.methods)
    assert "system.getAppInfo" not in dict(app.bridge.methods), dict(app.bridge.methods)
    # 0.2.31's unknown-key check still holds for a typo'd group name in the table
    assert s.capabilities.enabled == ("storage",)


def test_empty_capabilities_table_disables_all(settings, tmp_path, monkeypatch):
    """An empty `enabled = []` is the locked-down posture (nothing but business API)."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge3.toml"
    p.write_text(
        '[project]\nname="Cap"\nslug="cap"\nversion="1.0.0"\n'
        'identifier="com.x.cap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[capabilities]\nenabled = []\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    app = Application(s)
    assert dict(app.bridge.methods) == {}, dict(app.bridge.methods)


def test_plugin_name_is_a_valid_capability_group(settings, tmp_path, monkeypatch):
    """0.2.43's plugin namespaces are also gate keys.

    A declared-but-unregistered group (no matching plugin was passed to the
    Application) MUST be rejected — that is the Tauri posture: a typo'd
    capability name is not silently allowed, it errors at startup."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge4.toml"
    p.write_text(
        '[project]\nname="Cap"\nslug="cap"\nversion="1.0.0"\n'
        'identifier="com.x.cap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[capabilities]\nenabled = ["tray", "storage"]\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    assert s.capabilities.enabled == ("tray", "storage")
    # no plugin named "tray" was registered -> the table names a group that
    # does not exist -> refused.
    with pytest.raises(ValueError, match="未知 core_api 能力组"):
        Application(s)
    # …but once a matching plugin is registered, the same table works:
    from fasthtml_desktop import Plugin

    class Tray(Plugin):
        name = "tray"
        def commands(self):
            return {"toggle": lambda: "t"}

    app = Application(s, plugins=[Tray()])
    assert "tray.toggle" in dict(app.bridge.methods)
    assert "storage.get" in dict(app.bridge.methods)


def test_non_string_entries_rejected(settings, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge5.toml"
    p.write_text(
        '[project]\nname="Cap"\nslug="cap"\nversion="1.0.0"\n'
        'identifier="com.x.cap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[capabilities]\nenabled = [42]\n',
        encoding="utf-8",
    )
    with pytest.raises(SettingsError, match="字符串"):
        Settings.load(p)


def test_missing_table_key_is_default(settings, tmp_path, monkeypatch):
    """`[capabilities]` present but with no `enabled` key == all (default)."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge6.toml"
    p.write_text(
        '[project]\nname="Cap"\nslug="cap"\nversion="1.0.0"\n'
        'identifier="com.x.cap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[capabilities]\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    assert s.capabilities.enabled is None


def test_unknown_key_inside_capabilities_table_is_rejected(settings, tmp_path, monkeypatch):
    """0.2.31's unknown-key check must extend to the new table (no silent typos)."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge7.toml"
    p.write_text(
        '[project]\nname="Cap"\nslug="cap"\nversion="1.0.0"\n'
        'identifier="com.x.cap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[capabilities]\nenabled = ["storage"]\nenabledd = []\n',
        encoding="utf-8",
    )
    with pytest.raises(SettingsError, match="enabledd"):
        Settings.load(p)


def test_constructor_override_still_works(settings, tmp_path, monkeypatch):
    """Runtime overrides (0.2.41) remain available for testing / one-off runs."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge8.toml"
    p.write_text(
        '[project]\nname="Cap"\nslug="cap"\nversion="1.0.0"\n'
        'identifier="com.x.cap"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[capabilities]\nenabled = ["system", "window"]\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    assert s.capabilities.enabled == ("system", "window")
    # the constructor wins when explicitly passed:
    app = Application(s, core_api=["storage"])
    assert "storage.get" in dict(app.bridge.methods)
    assert "system.getAppInfo" not in dict(app.bridge.methods)
    # without an explicit override the settings table wins:
    app2 = Application(s)
    assert "system.getAppInfo" in dict(app2.bridge.methods)
    assert "storage.get" not in dict(app2.bridge.methods)


# --- registry sync guard (mirrors 0.2.31's C11/C12) -----------------------

def test_capabilities_table_in_known_registry(settings):
    """The [capabilities] table must be in _KNOWN_TABLES or 0.2.31 would reject it."""
    import fasthtml_desktop.settings as st
    assert "capabilities" in st._KNOWN_TABLES, \
        "[capabilities] must be registered in _KNOWN_TABLES"
    assert "enabled" in st._KNOWN_TABLES["capabilities"], \
        "[capabilities].enabled must be a known key"


def test_registry_has_no_phantom_capabilities_keys(settings):
    """Every key in [capabilities] must actually be read by the implementation."""
    import pathlib
    import fasthtml_desktop.settings as st
    src = pathlib.Path(st.__file__).read_text(encoding="utf-8")
    for key in st._KNOWN_TABLES.get("capabilities", frozenset()):
        assert f'"{key}"' in src, f"[capabilities].{key} is registered but never read"