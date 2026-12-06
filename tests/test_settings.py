"""Settings contract — vendored from PPX. TOML parse + validation + path resolution."""

import pytest

from fasthtml_desktop.settings import Settings, SettingsError


def _write_toml(tmp_path, **overrides):
    data = {
        "name": "DemoApp", "slug": "demoapp", "version": "1.0.0",
        "identifier": "com.example.demoapp", "developer": "Dev",
        "description": "demo", "website": "", "format": 6,
        "windowsAppId": "F35003AB-441A-C0A6-4527-937E6A02F789",
    }
    data.update(overrides.pop("project", {}))
    lines = ["[project]"] + [f'{k} = "{v}"' if not isinstance(v, int) else f"{k} = {v}" for k, v in data.items()]
    # Settings.load requires [compatibility]; supply defaults unless overridden.
    compat = overrides.pop("compatibility", {"pythonApi": "1.0", "javascriptApi": "1.0", "dataSchema": "1"})
    lines.append("\n[compatibility]")
    for k, v in compat.items():
        lines.append(f'{k} = "{v}"')
    for section, fields in overrides.items():
        lines.append(f"\n[{section}]")
        for k, v in fields.items():
            if isinstance(v, bool):
                lines.append(f"{k} = {str(v).lower()}")
            elif isinstance(v, (int, float)):
                lines.append(f"{k} = {v}")
            else:
                lines.append(f'{k} = "{v}"')
    path = tmp_path / "forge.toml"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_load_valid_config(tmp_path):
    cfg = Settings.load(_write_toml(tmp_path))
    assert cfg.project.name == "DemoApp"
    assert cfg.app_id == "com.example.demoapp.demoapp"
    assert cfg.python.modules == ("api.api",)
    assert cfg.window.width_ratio == pytest.approx(2 / 3)


def test_load_missing_config_raises(tmp_path):
    with pytest.raises(SettingsError):
        Settings.load(tmp_path / "nope.toml")


def test_missing_required_field_raises(tmp_path):
    path = tmp_path / "forge.toml"
    path.write_text('[project]\nname = "X"\n', encoding="utf-8")
    with pytest.raises(SettingsError, match="缺少配置"):
        Settings.load(path)


def test_bad_slug_raises(tmp_path):
    with pytest.raises(SettingsError, match="slug"):
        Settings.load(_write_toml(tmp_path, project={"slug": "Bad_Slug"}))


def test_bad_identifier_raises(tmp_path):
    with pytest.raises(SettingsError, match="identifier"):
        Settings.load(_write_toml(tmp_path, project={"identifier": "nosection"}))


def test_bad_ratio_raises(tmp_path):
    with pytest.raises(SettingsError, match="widthRatio"):
        Settings.load(_write_toml(tmp_path, window={"widthRatio": 1.5}))


def test_bad_boolean_raises(tmp_path):
    with pytest.raises(SettingsError, match="resizable"):
        Settings.load(_write_toml(tmp_path, window={"resizable": "yes"}))


def test_storage_filename_rejects_traversal(tmp_path):
    with pytest.raises(SettingsError, match="storage.filename"):
        Settings.load(_write_toml(tmp_path, storage={"filename": "../evil.json"}))


def test_app_data_dir_uses_identifier(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    cfg = Settings.load(_write_toml(tmp_path))
    assert "com.example.demoapp.demoapp" in str(cfg.app_data_dir)


def test_frontend_dir_dev_vs_frozen(tmp_path):
    cfg = Settings.load(_write_toml(tmp_path))
    assert cfg.frontend_dir == cfg.frontend_source_dir / "dist"
