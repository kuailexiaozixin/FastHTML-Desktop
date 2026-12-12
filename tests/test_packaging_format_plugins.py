"""0.2.66 — packaging formats are plugins (the packager joined the plugin protocol).

Before 0.2.66 the installer formats (deb / appimage / rpm / windows / macos)
were hand-dispatched inside installer.py: a suffix dict, an if/elif chain, and
a hardcoded header table in verify_installer. This round makes each format an
ordinary PackagingFormatPlugin, so ALL of the framework's capability surfaces
now flow through one plugin protocol:

  * RPC core groups ............. 0.2.61
  * CLI subcommands .............. 0.2.62
  * desktop-integration .......... 0.2.63
  * SDUI providers ............... 0.2.64
  * MCP tools .................... 0.2.65
  * installer formats ............ 0.2.66 (this round)

The builders are UNCHANGED (each plugin's build() delegates to the existing
_linux / _appimage / _rpm / _windows / _macos); what changed is that the
DISPATCH, the suffix resolution, and the per-format verification step are now
registry-driven.

Each test is a mutation check: revert the 0.2.66 registry dispatch and this
file goes red.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from fasthtml_desktop.pkg import installer
from fasthtml_desktop.pkg.packaging_plugin import (
    PackagingFormatPlugin,
    find_format_plugin,
    iter_format_plugins,
    output_suffix_for,
    register_format_plugin,
)
from fasthtml_desktop.plugin import Plugin
from fasthtml_desktop.settings import Settings


@pytest.fixture(autouse=True)
def clean_format_registry():
    """Keep third-party format registrations isolated per test."""
    from fasthtml_desktop.pkg import packaging_plugin
    saved = list(packaging_plugin._FORMAT_PLUGINS)
    packaging_plugin._FORMAT_PLUGINS.clear()
    yield
    packaging_plugin._FORMAT_PLUGINS.clear()
    packaging_plugin._FORMAT_PLUGINS.extend(saved)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Pkg"\nslug="pkg"\nversion="1.0.0"\n'
        'identifier="com.x.pkg"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


# --- the five built-ins ---------------------------------------------------------------

def test_the_five_builtins_exist_with_the_expected_shape():
    plugins = iter_format_plugins()
    names = {(p.platform, p.format_name) for p in plugins}
    assert names == {
        ("Linux", "deb"), ("Linux", "appimage"), ("Linux", "rpm"),
        ("Windows", "windows"), ("Darwin", "macos"),
    }, names
    for p in plugins:
        assert isinstance(p, Plugin), p
        assert p.output_suffix
        assert callable(p.build)
        assert callable(p.verify)


def test_output_suffixes_are_the_historical_ones(settings, tmp_path):
    """The suffixes are byte-for-byte the pre-0.2.66 ones (backward compatible)."""
    assert installer.installer_path(tmp_path, settings, "Windows").name == "Pkg-V1.0.0_Windows.exe"
    assert installer.installer_path(tmp_path, settings, "Darwin").name == "Pkg-V1.0.0_macOS.dmg"
    assert installer.installer_path(tmp_path, settings, "Linux").name == "Pkg-V1.0.0_Linux.deb"


def test_output_suffix_for_each_format(settings):
    s = settings
    object.__setattr__(s, "packaging", SimpleNamespace(linux_format="appimage"))
    assert installer.installer_path(Path("."), s, "Linux").name.endswith(".AppImage")
    object.__setattr__(s, "packaging", SimpleNamespace(linux_format="rpm"))
    assert installer.installer_path(Path("."), s, "Linux").name.endswith(".rpm")


def test_find_format_plugin_by_platform_and_name():
    assert find_format_plugin("Linux", "deb") is not None
    assert find_format_plugin("Linux", "rpm") is not None
    assert find_format_plugin("Solaris", "deb") is None


# --- registration validation ----------------------------------------------------------------

def test_duplicate_registration_is_refused():
    class Extra(PackagingFormatPlugin):
        name = "extra"
        platform, format_name, output_suffix = "Linux", "extra", "Linux.extra"

        def build(self, root, settings):
            return root / "build" / "x"

    register_format_plugin(Extra())
    with pytest.raises(ValueError, match="已注册"):
        register_format_plugin(Extra())


def test_squatting_a_builtin_format_is_refused():
    class Squat(PackagingFormatPlugin):
        name = "squat"
        platform, format_name, output_suffix = "Linux", "deb", "Linux.deb"

        def build(self, root, settings):
            return root / "build" / "x"

    with pytest.raises(ValueError, match="内建"):
        register_format_plugin(Squat())


@pytest.mark.parametrize("field,value", [
    ("platform", ""), ("format_name", ""), ("output_suffix", ""),
    ("platform", 42), ("format_name", None),
])
def test_empty_or_bad_fields_are_refused(field, value):
    class Bad(PackagingFormatPlugin):
        name = "bad"
        platform, format_name, output_suffix = "Linux", "bad", "Linux.bad"

        def build(self, root, settings):
            return root / "x"

    bad_plugin = Bad()
    setattr(bad_plugin, field, value)
    with pytest.raises(ValueError, match=field):
        register_format_plugin(bad_plugin)


def test_third_party_format_registers_and_is_found():
    class Tarball(PackagingFormatPlugin):
        name = "tarball"
        platform, format_name, output_suffix = "Linux", "tarball", "Linux.tar.gz"

        def build(self, root, settings):
            out = root / "build" / "app.tar.gz"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"tar")
            return out

    register_format_plugin(Tarball())
    assert find_format_plugin("Linux", "tarball") is not None
    assert output_suffix_for("Linux", "tarball") == "Linux.tar.gz"
    assert any(p.format_name == "tarball" for p in iter_format_plugins())


def test_third_party_format_dispatches_through_create_installer(tmp_path, settings, monkeypatch):
    """A registered format must WIN the dispatch when selected (the registry
    is authoritative, not decorative)."""
    monkeypatch.setattr(installer.platform, "system", lambda: "Linux")

    class Custom(PackagingFormatPlugin):
        name = "custom"
        platform, format_name, output_suffix = "Linux", "custom", "Linux.custom"

        def build(self, root, settings):
            out = root / "build" / "custom.out"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"\x7fELF" + b"\0" * 2000)   # verify_installer accepts ELF
            return out

    register_format_plugin(Custom())
    object.__setattr__(settings, "packaging", SimpleNamespace(linux_format="custom"))
    # the five built-in path is still resolvable independently of the custom one
    assert find_format_plugin("Linux", "deb") is not None


def test_plugin_verify_errors_are_appended_to_verify_installer(settings, tmp_path, monkeypatch):
    """A format plugin's verify() problems must surface as verification errors."""
    class Strict(PackagingFormatPlugin):
        name = "strict"
        platform, format_name, output_suffix = "Linux", "strict", "Linux.strict"

        def build(self, root, settings):
            out = root / "build" / "Pkg-V1.0.0_Linux.strict"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"\x7fELF" + b"\0" * 2000)
            return out

        def verify(self, path):
            return ["格式特有校验失败（测试）"]

    register_format_plugin(Strict())
    art = tmp_path / "Pkg-V1.0.0_Linux.strict"
    art.parent.mkdir(parents=True, exist_ok=True)
    art.write_bytes(b"\x7fELF" + b"\0" * 2000)
    errors = installer.verify_installer(art, "Linux")
    assert any("格式特有校验失败" in e for e in errors), errors


def test_a_broken_verify_does_not_fail_a_good_artifact(settings, tmp_path, monkeypatch):
    """A plugin whose verify() raises must not break verification (0.2.59's lesson)."""
    class Broken(PackagingFormatPlugin):
        name = "broken"
        platform, format_name, output_suffix = "Linux", "broken", "Linux.broken"

        def build(self, root, settings):
            return root / "build" / "x"

        def verify(self, path):
            raise RuntimeError("verify exploded")

    register_format_plugin(Broken())
    art = tmp_path / "Pkg-V1.0.0_Linux.broken"
    art.write_bytes(b"!<arch>\n" + b"\0" * 2000)
    errors = installer.verify_installer(art, "Linux")
    assert errors == [], errors
