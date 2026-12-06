"""Prove-It: PPX's ApplicationUpdater / icon / installer capabilities were
identified in the audit but never vendored. These pure-logic contracts must
hold before we wire them in (RED first).
"""
import pytest
from pathlib import Path

# These modules do not exist yet -> collection should fail (RED).
from fasthtml_desktop.update.application_update import ApplicationUpdater
from fasthtml_desktop.commands.icon import generate_icons, IconError
from fasthtml_desktop.pkg.installer import installer_path, verify_installer, PackagingError


# --- ApplicationUpdater pure helpers ----------------------------------------

def test_compare_versions():
    assert ApplicationUpdater.compare_versions("1.0.0", "1.0.1") is True
    assert ApplicationUpdater.compare_versions("1.0.0", "v1.0.0") is False
    assert ApplicationUpdater.compare_versions("2.0.0", "1.9.0") is False


def test_sha256_from_digest():
    h = "a" * 64
    assert ApplicationUpdater.sha256_from_digest(f"sha256:{h}") == h
    assert ApplicationUpdater.sha256_from_digest(f"SHA256:{h}") == h
    assert ApplicationUpdater.sha256_from_digest("md5:abc") is None
    assert ApplicationUpdater.sha256_from_digest("sha256:short") is None


def test_safe_asset_name():
    assert ApplicationUpdater.safe_asset_name("App-V1.0_Windows.exe") is True
    assert ApplicationUpdater.safe_asset_name("../evil.exe") is False
    assert ApplicationUpdater.safe_asset_name("..") is False
    assert ApplicationUpdater.safe_asset_name("bad\x00name.exe") is False


def test_select_asset_by_platform_and_arch(monkeypatch):
    monkeypatch.setattr("platform.system", lambda: "Windows")
    monkeypatch.setattr("platform.machine", lambda: "AMD64")
    assets = [
        {"name": "App_macOS.dmg"},
        {"name": "App_Windows_x64.exe", "label": "(x64)"},
        {"name": "App_Windows_arm64.exe", "label": "(arm64)"},
    ]
    picked = ApplicationUpdater.select_asset(assets)
    assert picked["name"] == "App_Windows_x64.exe"


def test_bytes_to_size():
    # Upstream PPX formats via round(float, decimals) -> keeps '.0'.
    assert ApplicationUpdater.bytes_to_size(512) == "512.0 B"
    assert ApplicationUpdater.bytes_to_size(2048) == "2.0 KB"


# --- icon --------------------------------------------------------------------

def test_generate_icons_requires_square(tmp_path):
    from PIL import Image
    src = tmp_path / "src.png"
    Image.new("RGB", (100, 200)).save(src)
    with pytest.raises(IconError, match="正方形"):
        generate_icons(src, tmp_path / "out")


def test_generate_icons_requires_512(tmp_path):
    from PIL import Image
    src = tmp_path / "src.png"
    Image.new("RGB", (100, 100)).save(src)
    with pytest.raises(IconError, match="512"):
        generate_icons(src, tmp_path / "out")


def test_generate_icons_missing_source(tmp_path):
    with pytest.raises(IconError, match="找不到"):
        generate_icons(tmp_path / "nope.png", tmp_path / "out")


# --- installer ---------------------------------------------------------------

def test_installer_path_per_platform(tmp_path):
    class S:
        class project:
            name = "Demo"
            version = "1.2.3"
    assert installer_path(tmp_path, S(), "Windows").name == "Demo-V1.2.3_Windows.exe"
    assert installer_path(tmp_path, S(), "Linux").name == "Demo-V1.2.3_Linux.deb"
    assert installer_path(tmp_path, S(), "Darwin").name == "Demo-V1.2.3_macOS.dmg"


def test_installer_path_unsupported(tmp_path):
    class S:
        class project:
            name = "Demo"; version = "1.0"
    with pytest.raises(PackagingError):
        installer_path(tmp_path, S(), "Plan9")


def test_verify_installer_missing_file(tmp_path):
    errors = verify_installer(tmp_path / "nope.exe", "Windows")
    assert errors and "不存在" in errors[0]


def test_verify_installer_windows_header(tmp_path):
    f = tmp_path / "a.exe"
    f.write_bytes(b"NOT_MZ" + b"x" * 2000)
    errors = verify_installer(f, "Windows")
    assert any("MZ" in e for e in errors)
