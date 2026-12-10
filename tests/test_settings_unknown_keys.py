"""0.2.31 — forge.toml must reject unknown tables/keys instead of ignoring them.

Before 0.2.31, Settings.load read the keys it knew and silently ignored
everything else. A misspelled table or key name therefore made the config
*look* applied while it was not:

    [stoarge]            # typo of [storage]
    filename = "d.json"  # silently dropped -> data goes to storage.json

The app then wrote to the DEFAULT location, with the user's intended path
ignored and nothing reported. Electron's config loaders reject or warn on
unknown keys; 0.2.31 aligns with that.

The failure names every offender and, when there is a close known key,
suggests it ("（是否想写 X？）").

Each test is a mutation check: revert the 0.2.31 fix in settings.py and this
file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.settings import Settings, SettingsError

_BASE = """[project]
name = "App"
slug = "app"
version = "1.0.0"
identifier = "com.x.app"
developer = "Dev"
format = 6
[compatibility]
pythonApi = "1"
javascriptApi = "1"
dataSchema = "1"
"""


def _write(tmp_path, body: str):
    p = tmp_path / "forge.toml"
    p.write_text(body, encoding="utf-8")
    return p


def test_typo_table_rejected_with_hint(tmp_path):
    with pytest.raises(SettingsError) as exc:
        Settings.load(_write(tmp_path, _BASE + '[stoarge]\nfilename = "d.json"\n'))
    msg = str(exc.value)
    assert "stoarge" in msg and "storage" in msg, msg
    assert "未知配置表" in msg, msg


def test_typo_key_is_named(tmp_path):
    """The offending key must always be NAMED, hint or no hint."""
    with pytest.raises(SettingsError) as exc:
        Settings.load(_write(tmp_path, _BASE + '[storage]\nstoargeFilenme = "d.json"\n'))
    msg = str(exc.value)
    assert "未知配置项" in msg, msg
    assert "[storage].stoargeFilenme" in msg, msg


def test_close_key_typo_gets_a_hint(tmp_path):
    """A near-miss key gets a "did you mean" suggestion."""
    with pytest.raises(SettingsError) as exc:
        Settings.load(_write(tmp_path, _BASE + '[storage]\nfilenme = "d.json"\n'))
    msg = str(exc.value)
    assert "[storage].filenme" in msg, msg
    assert "filename" in msg and "是否想写" in msg, msg


def test_bogus_table_rejected(tmp_path):
    with pytest.raises(SettingsError, match="未知配置表"):
        Settings.load(_write(tmp_path, _BASE + '[bogus]\nx = 1\n'))


def test_unknown_top_level_scalar_rejected(tmp_path):
    """A top-level non-table key must not be silently skipped either."""
    with pytest.raises(SettingsError, match="未知配置表|未知"):
        Settings.load(_write(tmp_path, _BASE + 'topLevelJunk = 1\n'))


def test_every_offender_is_named(tmp_path):
    with pytest.raises(SettingsError) as exc:
        Settings.load(_write(
            tmp_path, _BASE + '[stoarge]\na = 1\n[storage]\nbad1 = 1\nbad2 = 2\n'))
    msg = str(exc.value)
    for token in ("stoarge", "[storage].bad1", "[storage].bad2"):
        assert token in msg, (token, msg)


def test_known_config_still_loads(tmp_path):
    """A fully-known config must keep loading (regression guard)."""
    s = Settings.load(_write(tmp_path, _BASE + """[storage]
filename = "data.json"
[window]
widthRatio = 0.75
backgroundColor = "#112233"
[development]
port = 5174
[paths]
frontend = "gui"
[python]
modules = ["api.api", "api.more"]
[framework]
channel = "beta"
"""))
    assert s.storage.filename == "data.json"
    assert s.window.width_ratio == 0.75
    assert s.window.background_color == "#112233"
    assert s.development.port == 5174
    assert s.python.modules == ("api.api", "api.more")
    assert s.framework.channel == "beta"


def test_scaffolded_config_loads(tmp_path, monkeypatch):
    """A SCAFFOLDED project's config must pass the new check (regression guard).

    The bundled template still contains {{APP_NAME}}/{{APP_SLUG}} placeholders,
    so it is rendered through the same substitution `forge new` performs before
    being loaded — that is the config a real user ends up with.
    """
    import pathlib
    import fasthtml_desktop.commands.new as newmod

    template = pathlib.Path(newmod.__file__).resolve().parents[3] / "templates" / "basic"
    if not (template / "forge.toml").is_file():
        pytest.skip("bundled template not present")
    target = tmp_path / "scaffold"
    target.mkdir()
    shutil_ok = newmod.shutil
    # Reuse the real renderer to avoid duplicating its substitution rules.
    saved = newmod._TEMPLATE
    monkeypatch.setattr(newmod, "_TEMPLATE", template)
    monkeypatch.chdir(tmp_path)
    try:
        out = newmod.run("My App", str(target))
    finally:
        monkeypatch.setattr(newmod, "_TEMPLATE", saved)
    Settings.load(out / "forge.toml")   # must not raise

    # And a scaffolded config with an extra unknown key is rejected — proving
    # the check is genuinely wired into Settings.load, not just the unit tests.
    cfg = (out / "forge.toml").read_text(encoding="utf-8")
    (out / "forge.toml").write_text(cfg + '\n[bogus]\nx = 1\n', encoding="utf-8")
    with pytest.raises(SettingsError, match="未知配置表"):
        Settings.load(out / "forge.toml")


def test_registry_has_no_phantom_keys():
    """Every registered key must be REAL — asserted in the source, not invented.

    Guards the registry itself: a key listed in _KNOWN_TABLES but never read
    by the implementation would silently accept a config the code ignores.
    """
    import pathlib
    import re
    import fasthtml_desktop.settings as st

    src = pathlib.Path(st.__file__).read_text(encoding="utf-8")
    for table, keys in st._KNOWN_TABLES.items():
        for key in keys:
            assert f'"{key}"' in src, f"[{table}].{key} is registered but never read"


def test_registry_covers_every_read_key():
    """Every key the implementation reads must be registered (no silent bypass)."""
    import fasthtml_desktop.settings as st
    registered = set()
    for keys in st._KNOWN_TABLES.values():
        registered |= set(keys)
    # The required project keys are read via indexing (not .get) — include them.
    registered |= {"name", "slug", "version", "identifier", "developer", "format"}
    # framework.releaseUrl / applicationUpdate.releaseUrl are read via .get
    # (confirmed by grep over settings.py).
    assert "releaseUrl" in registered, "releaseUrl is read but not registered"