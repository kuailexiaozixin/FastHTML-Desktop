"""Prove-It: `forge new` + `forge build` was IMPOSSIBLE.

The vendored spec.py (from PPX, which has a Vue build) requires gui/dist to exist.
But FastHTML-Desktop is server-rendered — `forge new` generates NO gui/dist, so
create_spec() raised FileNotFoundError('缺少前端产物') for every scaffolded app.
The frontend dir is optional for SSR apps: package it only when present.
"""
from __future__ import annotations

import platform

import pytest

from fasthtml_desktop.pkg.spec import create_spec
from fasthtml_desktop.settings import Settings


@pytest.fixture
def ssr_project(tmp_path):
    (tmp_path / "forge.toml").write_text(
        '[project]\nname="SSR"\nslug="ssr"\nversion="1.0.0"\n'
        'identifier="com.x.ssr"\ndeveloper="D"\nformat=6\n'
        'windowsAppId="F35003AB-441A-C0A6-4527-937E6A02F789"\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    assets = tmp_path / "forge" / "assets"
    assets.mkdir(parents=True)
    suffix = {"Darwin": "icns", "Windows": "ico"}.get(platform.system(), "png")
    (assets / f"logo.{suffix}").write_bytes(b"\x89PNG\r\n\x1a\n")
    return Settings.load(tmp_path / "forge.toml")


def test_spec_builds_without_frontend_dist_for_ssr_app(ssr_project):
    # gui/dist does NOT exist (server-rendered app) — spec must still be generated.
    assert not ssr_project.frontend_dir.exists()
    spec = create_spec(ssr_project.project_root, ssr_project, console=False)
    assert spec.exists() and "collect_submodules('fasthtml')" in spec.read_text(encoding="utf-8")


def test_spec_includes_frontend_when_present(ssr_project):
    ssr_project.frontend_dir.mkdir(parents=True)
    (ssr_project.frontend_dir / "index.html").write_text("<h1>x</h1>", encoding="utf-8")
    spec = create_spec(ssr_project.project_root, ssr_project, console=False)
    assert "'web'" in spec.read_text(encoding="utf-8")  # datas still added when present
