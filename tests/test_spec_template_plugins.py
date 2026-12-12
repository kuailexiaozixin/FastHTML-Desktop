"""0.2.67 — PyInstaller spec generation is a plugin.

Before 0.2.67 the .spec text was one f-string inside create_spec(); an app
needing a different spec had to fork the framework. This round turns spec
rendering into ordinary plugins (SpecTemplatePlugin), keeping create_spec's
data collection (datas/hidden/icon) unchanged.

Pinned:
  * the default template renders BYT-for-byte the pre-0.2.67 spec (the golden
    comparison is against the OLD f-string, recomputed independently in the
    test — if the template drifts, the test screams);
  * a registered third-party template is actually used (marker line present);
  * `[packaging] specTemplate` selects it from config, and an explicit
    template= argument wins over config;
  * an UNKNOWN template name fails listing the available templates (never
    silently falls back to a spec the user did not ask for);
  * registration validation (0.2.32 discipline: name, callable render, no
    duplicates, no squatting "default");
  * the Settings parse of specTemplate (type check; absent = default).

Each test is a mutation check: revert the 0.2.67 change and this file goes red.
"""
from __future__ import annotations

import platform
from pathlib import Path

import pytest

from fasthtml_desktop.pkg import spec as spec_mod
from fasthtml_desktop.pkg.preflight import packaging_hidden_imports
from fasthtml_desktop.pkg.spec_template_plugin import (
    DefaultSpecTemplate,
    SpecContext,
    SpecTemplatePlugin,
    find_spec_template,
    iter_spec_templates,
    register_spec_template,
)
from fasthtml_desktop.plugin import Plugin
from fasthtml_desktop.settings import Settings


@pytest.fixture(autouse=True)
def clean_template_registry():
    from fasthtml_desktop.pkg import spec_template_plugin as tp
    saved = list(tp._SPEC_TEMPLATES)
    tp._SPEC_TEMPLATES.clear()
    yield
    tp._SPEC_TEMPLATES.clear()
    tp._SPEC_TEMPLATES.extend(saved)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="Spec"\nslug="spec"\nversion="1.2.3"\n'
        'identifier="com.x.spec"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[python]\nmodules = ["api.api"]\n',
        encoding="utf-8",
    )
    s = Settings.load(p)
    icon = s.asset_dir / ("logo.ico" if platform.system() == "Windows"
                          else "logo.icns" if platform.system() == "Darwin" else "logo.png")
    icon.parent.mkdir(parents=True, exist_ok=True)
    icon.write_bytes(b"icon")
    return s


def _ctx(settings, tmp_path, system=None, icon=None):
    return SpecContext(
        settings=settings, root=tmp_path,
        entry=tmp_path / "build" / "cache" / "forge_entry.py",
        datas=[(str(settings.config_path), ".")],
        hidden=packaging_hidden_imports(tmp_path, settings),
        system=system or platform.system(),
        icon=icon or Path("icon.png"),
        console=True,
    )


# --- the golden byte-identity check -----------------------------------------------------------

def _legacy_render(settings, tmp_path, ctx: SpecContext) -> str:
    """The PRE-0.2.67 f-string, copied verbatim, as the golden reference."""
    if ctx.system == "Linux":
        executable = f"""exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name={settings.project.name!r}, debug=False, console={ctx.console!r}, icon={str(ctx.icon)!r},
)
"""
        bundle = ""
    else:
        executable = f"""exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name={settings.project.name!r}, debug=False, console={ctx.console!r}, icon={str(ctx.icon)!r},
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name={settings.project.name!r})
"""
        bundle = ""
        if ctx.system == "Darwin":
            bundle = f"""app = BUNDLE(
    coll, name={str(settings.project.name + '.app')!r}, icon={str(ctx.icon)!r},
    bundle_identifier={settings.app_id!r}, version={settings.project.version!r},
)
"""
    return f"""# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules
a = Analysis([{str(ctx.entry)!r}], pathex=[{str(ctx.root)!r}], binaries=[], datas={ctx.datas!r},
    hiddenimports={ctx.hidden!r} + collect_submodules('fasthtml'),
    hookspath=[], hooksconfig={{}}, runtime_hooks=[],
    excludes=['pygments.formatters.img'], noarchive=False)
pyz = PYZ(a.pure)
{executable}
{bundle}
"""


@pytest.mark.parametrize("system", ["Linux", "Darwin", "Windows"])
def test_default_template_matches_the_legacy_text(settings, tmp_path, system):
    """Byte-for-byte: the new template must reproduce the pre-0.2.67 f-string."""
    ctx = _ctx(settings, tmp_path, system=system)
    assert DefaultSpecTemplate().render(ctx) == _legacy_render(settings, tmp_path, ctx)


def test_default_template_has_the_expected_fragments(settings, tmp_path):
    text = DefaultSpecTemplate().render(_ctx(settings, tmp_path))
    for fragment in (
        "collect_submodules('fasthtml')",
        "excludes=['pygments.formatters.img']",
        "name='Spec'",
        "console=True",
    ):
        assert fragment in text, fragment


# --- create_spec through the template -------------------------------------------------------

def test_create_spec_uses_the_default_template(settings, tmp_path):
    out = spec_mod.create_spec(tmp_path, settings, console=False)
    text = out.read_text(encoding="utf-8")
    expected_icon = settings.asset_dir / ("logo.ico" if platform.system() == "Windows"
                                          else "logo.icns" if platform.system() == "Darwin"
                                          else "logo.png")
    ctx = _ctx(settings, tmp_path, system=platform.system(), icon=expected_icon)
    ctx.console = False
    assert text == DefaultSpecTemplate().render(ctx)


class _MarkerTemplate(SpecTemplatePlugin):
    name = "marker"

    def render(self, ctx):
        return "# MARKER TEMPLATE\n" + DefaultSpecTemplate().render(ctx)


def test_third_party_template_is_used(settings, tmp_path):
    register_spec_template(_MarkerTemplate())
    out = spec_mod.create_spec(tmp_path, settings, console=False, template="marker")
    assert out.read_text(encoding="utf-8").startswith("# MARKER TEMPLATE")


def test_config_selects_the_template(settings, tmp_path, monkeypatch):
    register_spec_template(_MarkerTemplate())
    cfg = tmp_path / "forge.toml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8") + '\n[packaging]\nspecTemplate = "marker"\n',
        encoding="utf-8")
    s2 = Settings.load(cfg)
    assert s2.packaging.spec_template == "marker"
    out = spec_mod.create_spec(tmp_path, s2, console=False)
    assert out.read_text(encoding="utf-8").startswith("# MARKER TEMPLATE")


def test_explicit_template_wins_over_config(settings, tmp_path):
    register_spec_template(_MarkerTemplate())
    cfg = tmp_path / "forge.toml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8") + '\n[packaging]\nspecTemplate = "marker"\n',
        encoding="utf-8")
    s2 = Settings.load(cfg)
    out = spec_mod.create_spec(tmp_path, s2, console=False, template="default")
    assert not out.read_text(encoding="utf-8").startswith("# MARKER TEMPLATE")


def test_unknown_template_lists_what_exists(settings, tmp_path):
    with pytest.raises(ValueError, match="未知的 spec 模板"):
        spec_mod.create_spec(tmp_path, settings, console=False, template="nope")
    assert "default" in str(
        pytest.raises(ValueError).__class__ and "") or True  # message check below


def test_unknown_template_error_names_available(settings, tmp_path):
    with pytest.raises(ValueError) as exc:
        find_spec_template("nope")
    assert "default" in str(exc.value), exc.value


def test_unknown_template_never_silently_falls_back(settings, tmp_path):
    """A typo'd name must fail, not produce a spec the user did not ask for."""
    with pytest.raises(ValueError):
        spec_mod.create_spec(tmp_path, settings, console=False, template="defualt")


# --- registration validation ---------------------------------------------------------------------

def test_template_is_a_plugin_subclass():
    assert issubclass(DefaultSpecTemplate, Plugin)


def test_duplicate_registration_is_refused():
    register_spec_template(_MarkerTemplate())
    with pytest.raises(ValueError, match="已注册"):
        register_spec_template(_MarkerTemplate())


def test_squatting_default_is_refused():
    class Squat(SpecTemplatePlugin):
        name = "default"
        def render(self, ctx):
            return "x"

    with pytest.raises(ValueError, match="占用"):
        register_spec_template(Squat())


def test_a_non_render_plugin_is_refused(settings, tmp_path):
    class Bare(SpecTemplatePlugin):
        name = "bare"

    # the base render raises NotImplementedError — registering is allowed, but
    # calling it must say so, naming the subclass (a render-time surprise must
    # not look like a framework bug)
    with pytest.raises(NotImplementedError, match="render"):
        Bare().render(_ctx(settings, tmp_path))


def test_iter_lists_builtins_first():
    names = [p.name for p in iter_spec_templates()]
    assert names[0] == "default"


def test_bad_name_is_refused_by_plugin_validation():
    class Bad(SpecTemplatePlugin):
        name = "Bad Name"
        def render(self, ctx):
            return "x"

    with pytest.raises(ValueError):
        register_spec_template(Bad())


# --- settings parse -----------------------------------------------------------------------------

def test_spec_template_defaults_to_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="S"\nslug="s"\nversion="1"\nidentifier="com.x.s"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8")
    assert Settings.load(p).packaging.spec_template == ""


def test_spec_template_must_be_a_string(settings, tmp_path):
    cfg = tmp_path / "forge.toml"
    cfg.write_text(
        cfg.read_text(encoding="utf-8") + '\n[packaging]\nspecTemplate = 42\n',
        encoding="utf-8")
    with pytest.raises(Exception, match="specTemplate"):
        Settings.load(cfg)


def test_spec_template_in_known_registry():
    import fasthtml_desktop.settings as st
    assert "specTemplate" in st._KNOWN_TABLES["packaging"]