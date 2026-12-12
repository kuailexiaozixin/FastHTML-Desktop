"""0.2.105 — download_dir derives from app_data_dir (the 0.2.103 root-cause fix).

Before 0.2.105, `Settings.download_dir` was hard-derived as
`Path.home() / "Downloads"`: update artifacts landed in the operator's
personal Downloads folder, and XDG_DATA_HOME (the test-isolation lever)
could not redirect them — end-to-end updater tests leaked payloads into the
real profile. Now download_dir is `app_data_dir / "downloads"`, so the
XDG-first app_data_dir governs both.

Each test is a mutation check: revert the 0.2.105 derivation and this file
goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.settings import Settings


@pytest.fixture
def _settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="DD"\nslug="ddt"\nversion="1.0.0"\n'
        'identifier="com.x.ddt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p), tmp_path


def test_download_dir_is_derived_from_app_data_dir(_settings):
    settings, _tmp = _settings
    assert settings.download_dir == settings.app_data_dir / "downloads"


def test_download_dir_is_isolated_by_xdg(_settings):
    """The isolation property whose absence caused the 0.2.103 leak."""
    settings, tmp_path = _settings
    assert str(settings.download_dir).startswith(str(tmp_path)), settings.download_dir
    assert Path.home() not in settings.download_dir.parents or \
        str(tmp_path) in str(settings.download_dir)


def test_download_dir_is_not_the_users_downloads_folder(_settings):
    settings, _tmp = _settings
    assert settings.download_dir != Path.home() / "Downloads"
