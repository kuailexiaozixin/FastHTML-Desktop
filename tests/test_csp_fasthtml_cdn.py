"""0.2.135 — the FastHTML CDN opt-in, at the settings and CSP layers.

Before this, FastHTML's own default CDN assets (htmx/fasthtml/surreal/css)
were blocked by the framework's self-only CSP with no supported way to turn
them on: an app either patched CSP by hand or lost FastHTML's client-side
behavior silently. The opt-in is deliberately NARROW and OFF by default:
allow only jsdelivr (FastHTML's default CDN), only when declared.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.csp import FASTHTML_CDN_DIRECTIVES, build_csp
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


def _load(tmp_path, csp_body: str = "") -> Settings:
    p = tmp_path / "forge.toml"
    p.write_text(_BASE + csp_body, encoding="utf-8")
    return Settings.load(p)


def test_csp_table_is_optional_and_defaults_to_strict(tmp_path):
    s = _load(tmp_path)
    assert s.csp.allow_fasthtml_cdn is False


def test_csp_allow_fasthtml_cdn_true_is_loaded(tmp_path):
    s = _load(tmp_path, "[csp]\nallowFastHtmlCdn = true\n")
    assert s.csp.allow_fasthtml_cdn is True


def test_csp_allow_fasthtml_cdn_must_be_a_bool(tmp_path):
    with pytest.raises(SettingsError, match="allowFastHtmlCdn"):
        _load(tmp_path, '[csp]\nallowFastHtmlCdn = "yes"\n')


def test_csp_unknown_key_is_refused(tmp_path):
    with pytest.raises(SettingsError, match="未知配置项"):
        _load(tmp_path, "[csp]\nallowfasthtmlcdn = true\n")


def test_default_csp_does_not_allow_any_cdn():
    policy = build_csp("http://127.0.0.1:5173")
    assert "cdn.jsdelivr.net" not in policy
    assert "script-src 'self';" in policy or "script-src 'self'" in policy


def test_fasthtml_cdn_directives_are_jsdelivr_only():
    joined = "; ".join(FASTHTML_CDN_DIRECTIVES)
    assert "cdn.jsdelivr.net" in joined
    # Never broaden beyond the one origin FastHTML's defaults use.
    assert "https://*" not in joined and "* " not in f" {joined} "


def test_build_asgi_applies_the_narrow_opt_in(tmp_path):
    from fastapi.testclient import TestClient

    from fasthtml_desktop import Application

    s = _load(tmp_path, "[csp]\nallowFastHtmlCdn = true\n")
    app = Application(s).build_asgi()
    policy = TestClient(app).get("/").headers["content-security-policy"]
    assert "script-src 'self' https://cdn.jsdelivr.net" in policy, policy
    assert "default-src 'self' https://cdn.jsdelivr.net" in policy, policy
    # Still no wildcard / arbitrary-origin loosening.
    assert "*" not in policy, policy


def test_build_asgi_default_policy_has_no_cdn(tmp_path):
    from fastapi.testclient import TestClient

    from fasthtml_desktop import Application

    s = _load(tmp_path)
    app = Application(s).build_asgi()
    policy = TestClient(app).get("/").headers["content-security-policy"]
    assert "cdn.jsdelivr.net" not in policy, policy
    assert "script-src 'self'" in policy, policy