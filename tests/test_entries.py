"""Desktop entries contract — vendored from wesktop entries.py (MIT).

Cross-platform desktop entry creation/removal. Tests use pure helpers and
monkeypatch platform/system dirs so they stay hermetic.
"""

import pytest

from fasthtml_desktop.desktop import entries


@pytest.fixture(autouse=True)
def fake_platform(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Linux")


def test_launcher_name_slug():
    assert entries.launcher_name("My App") == "my-app-open"


def test_quote_windows_command():
    assert entries.quote_windows_command(["C:\\Program Files\\app.exe", "--arg"]) == \
        '"C:\\Program Files\\app.exe" --arg'


def test_split_windows_command_quoted_target():
    target, args = entries._split_windows_command('"C:\\Program Files\\app.exe" --flag')
    assert target == "C:\\Program Files\\app.exe"
    assert args == "--flag"


def test_split_windows_command_ambiguous_path_rejected():
    with pytest.raises(ValueError, match="Ambiguous|Double-quote"):
        entries._split_windows_command("C:\\Program Files\\app.exe --flag")


def test_split_windows_command_empty_rejected():
    with pytest.raises(ValueError):
        entries._split_windows_command("   ")


def test_create_launcher_posix(tmp_path, monkeypatch):
    monkeypatch.setattr(entries, "_launcher_dir", lambda: tmp_path)
    p = entries.create_launcher("My App", "/usr/bin/app --flag")
    assert p.exists()
    assert "exec /usr/bin/app --flag" in p.read_text(encoding="utf-8")
    import sys as _sys
    if _sys.platform != "win32":  # Windows chmod has no execute bit semantics
        assert p.stat().st_mode & 0o111


def test_create_and_remove_launcher(tmp_path, monkeypatch):
    monkeypatch.setattr(entries, "_launcher_dir", lambda: tmp_path)
    entries.create_launcher("My App", "/usr/bin/app")
    assert entries.remove_launcher("My App") is True
    assert entries.remove_launcher("My App") is False


def test_create_and_remove_entry_linux(tmp_path, monkeypatch):
    monkeypatch.setattr(entries, "_linux_apps_dir", lambda: tmp_path)
    monkeypatch.setattr(entries, "_linux_icons_dir", lambda: tmp_path / "icons")
    p = entries.create_entry("MyApp", "/usr/bin/app", comment="demo")
    assert p.exists()
    txt = (tmp_path / "MyApp.desktop").read_text(encoding="utf-8")
    assert "[Desktop Entry]" in txt and "Exec=/usr/bin/app" in txt
    assert entries.entry_exists("MyApp") is True
    assert entries.remove_entry("MyApp") is True
    assert entries.entry_exists("MyApp") is False


def test_entry_exists_linux(tmp_path, monkeypatch):
    monkeypatch.setattr(entries, "_linux_apps_dir", lambda: tmp_path)
    assert entries.entry_exists("MyApp") is False
    (tmp_path / "MyApp.desktop").write_text("[Desktop Entry]", encoding="utf-8")
    assert entries.entry_exists("MyApp") is True
