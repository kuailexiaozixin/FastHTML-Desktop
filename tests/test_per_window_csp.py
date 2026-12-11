"""0.2.51 — per-window CSP policies (deepening G04/G07; Tauri per-capability CSP).

0.2.48 shipped ONE Content-Security-Policy for every page. Tauri's capability
model can grant a different policy per window — an untrusted secondary window
gets a stricter one than the primary. This adds the registry that makes that
possible while keeping the single-policy behaviour as the DEFAULT (a window
with no registered policy inherits the default, never "no header").

The registry maps window labels (the same labels as the 0.2.49
WindowRegistry) to policy strings.

Each test is a mutation check: revert the 0.2.51 fix in per_window_csp.py and
this file goes red.
"""
from __future__ import annotations

import pytest

from fasthtml_desktop.csp import build_csp
from fasthtml_desktop.per_window_csp import DEFAULT_LABEL, CspRegistry


@pytest.fixture
def registry():
    return CspRegistry(build_csp("http://127.0.0.1:5173"))


# --- construction ---------------------------------------------------------------

def test_empty_default_rejected():
    with pytest.raises(ValueError, match="默认 CSP"):
        CspRegistry("")
    with pytest.raises(ValueError, match="默认 CSP"):
        CspRegistry("   ")


def test_default_is_readable(registry):
    assert registry.default == build_csp("http://127.0.0.1:5173")


# --- registration ----------------------------------------------------------------

def test_register_and_resolve(registry):
    strict = build_csp("http://127.0.0.1:5173", ["img-src 'none'", "script-src 'none'"])
    registry.register("w2", strict)
    assert registry.resolve("w2") == strict
    assert registry.labels() == ["w2"]


def test_register_accepts_a_plain_string(registry):
    """The registry stores STRINGS, so a test can pin a literal policy."""
    registry.register("w2", "default-src 'none'")
    assert registry.resolve("w2") == "default-src 'none'"


@pytest.mark.parametrize("bad_label", ["", "   "])
def test_blank_label_refused(registry, bad_label):
    with pytest.raises(ValueError, match="label"):
        registry.register(bad_label, "default-src 'self'")


def test_blank_policy_refused(registry):
    with pytest.raises(ValueError, match="策略"):
        registry.register("w2", "   ")


def test_label_is_trimmed(registry):
    registry.register("  w2  ", "default-src 'self'")
    assert registry.resolve("w2") == "default-src 'self'"
    assert registry.resolve("  w2  ") == "default-src 'self'"


# --- resolution -------------------------------------------------------------------

def test_unknown_label_falls_back_to_default(registry):
    """0.2.48's posture: every served page carries a policy. An unconfigured
    window therefore inherits the default rather than getting no header."""
    registry.register("w2", "default-src 'none'")
    assert registry.resolve("w3") == registry.default
    assert registry.resolve(None) == registry.default
    assert registry.resolve("") == registry.default


def test_default_label_constant_is_stable():
    """The primary window's label is pinned so callers can key off it."""
    assert DEFAULT_LABEL == "main"


def test_set_default_replaces_the_fallback(registry):
    registry.set_default("default-src 'none'")
    assert registry.default == "default-src 'none'"
    assert registry.resolve("anything") == "default-src 'none'"


def test_set_default_rejects_blank(registry):
    with pytest.raises(ValueError, match="默认 CSP"):
        registry.set_default("")


def test_unregister_returns_to_default(registry):
    registry.register("w2", "default-src 'none'")
    assert registry.resolve("w2") == "default-src 'none'"
    assert registry.unregister("w2") is True
    assert registry.resolve("w2") == registry.default
    assert registry.unregister("w2") is False


def test_len_counts_registrations(registry):
    assert len(registry) == 0
    registry.register("a", "default-src 'self'")
    registry.register("b", "default-src 'self'")
    assert len(registry) == 2


def test_re_register_overrides(registry):
    registry.register("w2", "default-src 'self'")
    registry.register("w2", "default-src 'none'")
    assert registry.resolve("w2") == "default-src 'none'"


def test_strict_window_scenario(registry):
    """The concrete use case: the primary keeps rich policies, an untrusted
    secondary window is locked down."""
    rich = build_csp("http://127.0.0.1:5173", ["img-src 'self' data: https://cdn.example.com"])
    strict = build_csp("http://127.0.0.1:5173",
                       ["default-src 'none'", "script-src 'none'", "style-src 'none'"])
    registry.register("main", rich)
    registry.register("webview-2", strict)
    assert registry.resolve("main") == rich
    assert registry.resolve("webview-2") == strict
    # and an unconfigured third window still gets the app default
    assert registry.resolve("w3") == registry.default