"""Desktop entries edge cases — parity with wesktop tests/test_entries.py's
Windows command handling and percent-escaping cases (my 9-case suite lacked these).
"""
import pytest

from fasthtml_desktop.desktop import entries


@pytest.fixture(autouse=True)
def fake_platform(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")


def test_exec_escapes_percent(tmp_path, monkeypatch):
    monkeypatch.setattr(entries, "_linux_apps_dir", lambda: tmp_path)
    p = entries.create_entry("App", "/usr/bin/app %U")
    assert "Exec=/usr/bin/app %%U" in (tmp_path / "App.desktop").read_text(encoding="utf-8")


def test_create_with_theme_icon_name(tmp_path, monkeypatch):
    monkeypatch.setattr(entries, "_linux_apps_dir", lambda: tmp_path)
    entries.create_entry("App", "/usr/bin/app", icon="application-x-executable")
    assert "Icon=application-x-executable" in (tmp_path / "App.desktop").read_text(encoding="utf-8")


def test_create_launcher_rejected_on_windows(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Windows")
    with pytest.raises(OSError, match="not supported"):
        entries.create_launcher("App", "cmd")


def test_split_unquoted_target_without_spaces():
    assert entries._split_windows_command("app.exe --flag") == ("app.exe", "--flag")


def test_split_unterminated_quote_rejected():
    with pytest.raises(ValueError, match="Unterminated"):
        entries._split_windows_command('"C:\\Program Files\\app.exe')


def test_quote_no_quotes_when_not_needed():
    assert entries.quote_windows_command(["app.exe", "--flag"]) == "app.exe --flag"


def test_quote_round_trips_through_split():
    parts = ["C:\\Program Files\\app.exe", "--flag"]
    assert entries._split_windows_command(entries.quote_windows_command(parts)) == (parts[0], parts[1])


def test_embedded_quote_rejected():
    with pytest.raises(ValueError, match="Embedded double quote"):
        entries.quote_windows_command(['bad"part'])


def test_unsupported_platform(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Plan9")
    with pytest.raises(OSError, match="Unsupported"):
        entries.create_entry("App", "cmd")
