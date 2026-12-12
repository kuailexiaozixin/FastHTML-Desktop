"""Prove-It: fasthtml-desktop skill requires `--collect-submodules fasthtml` when
packaging. The vendored spec.py came from PPX (Vue frontend, no FastHTML) and its
hiddenimports only listed business modules — bundled FastHTML apps would miss
FastHTML's dynamically-imported submodules at runtime (ModuleNotFoundError, and
the smoke test could pass falsely because the entry import is static).

Also per pywebview skill: pywebview ships its own PyInstaller hook (collects
webview/lib, js, platform backends) — we must NOT hand-add it, and must NOT use
--hidden-import webview. This test pins both decisions.
"""
from __future__ import annotations

from pathlib import Path

import platform

import pytest

from fasthtml_desktop.pkg.spec import create_spec
from fasthtml_desktop.settings import Settings


@pytest.fixture
def pack_project(tmp_path):
    (tmp_path / "forge.toml").write_text(
        '[project]\nname="Pack"\nslug="pack"\nversion="1.0.0"\n'
        'identifier="com.x.pack"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    (tmp_path / "gui" / "dist").mkdir(parents=True)
    assets = tmp_path / "forge" / "assets"
    assets.mkdir(parents=True)
    suffix = {"Darwin": "icns", "Windows": "ico"}.get(platform.system(), "png")
    (assets / f"logo.{suffix}").write_bytes(b"\x89PNG\r\n\x1a\n")
    return Settings.load(tmp_path / "forge.toml")


def test_spec_collects_fasthtml_submodules(pack_project):
    spec = create_spec(pack_project.project_root, pack_project, console=False)
    text = spec.read_text(encoding="utf-8")
    # Skill rule: --collect-submodules fasthtml (spec form: collect_submodules('fasthtml'))
    assert "collect_submodules" in text
    assert "fasthtml" in text
    # The helper must be imported in the spec so it executes under PyInstaller.
    assert "from PyInstaller.utils.hooks import collect_submodules" in text


def test_spec_does_not_hand_add_webview(pack_project):
    """pywebview has its own hook; hand-adding it is explicitly discouraged."""
    spec = create_spec(pack_project.project_root, pack_project, console=False)
    text = spec.read_text(encoding="utf-8")
    assert "collect_submodules('webview')" not in text
    assert "hiddenimports=['webview'" not in text


def test_spec_hidden_includes_preflight_extras_but_not_webview(pack_project):
    """0.2.140: the preflight must actually reach the spec.

    Optional extras imported only inside plugin functions (pynput/cryptography)
    MUST be declared as hidden imports; pywebview must NOT be hand-added
    because it ships its own PyInstaller hook.
    """
    spec = create_spec(pack_project.project_root, pack_project, console=False)
    text = spec.read_text(encoding="utf-8")
    assert "'pynput'" in text, text
    assert "'cryptography'" in text, text
    assert "'api.api'" in text, text
    assert "'pywebview'" not in text, text
    assert "'webview'" not in text, text


def test_default_spec_disables_upx(pack_project):
    """pyinstaller skill iron rule: NO UPX (false-positive AV magnet).

    The default template must emit ``upx=False`` — never ``upx=True`` — in
    the COLLECT stage whose platform carries it (macOS/Windows). Linux's
    flat EXE has no COLLECT stage, so the assertion is about the absence of
    any enabling switch anywhere in the generated text.
    """
    spec = create_spec(pack_project.project_root, pack_project, console=False)
    text = spec.read_text(encoding="utf-8")
    assert "upx=True" not in text, text
    if platform.system() != "Linux":
        assert "upx=False" in text, text
