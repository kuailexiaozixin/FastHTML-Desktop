"""0.2.70 — Ed25519 signing is a plugin (the 0.2.54 primitives, bridge-exposed).

Before 0.2.70 the signing primitives (update/signing.py) were reachable only
from Python; an app implementing its own signed-artifact protocol had to
re-plumb key handling through a business @api_method.

SigningPlugin (namespace `signing`) exposes them over the bridge, following
0.2.54's optional-dependency contract and 0.2.59's honest-capability discipline:

    signing.capability / generateKeypair / sign / verify / signB64 / verifyB64

Safety/diagnostics pinned by tests:
  * a missing cryptography backend is SIGNING_BACKEND_MISSING naming the
    [signing] extra (capability and commands share one probe);
  * a malformed key or base64 is INVALID_PARAMS naming the field (never the
    bridge's generic INTERNAL_ERROR);
  * verify() == False is a RESULT, not an RPC error.

Each test is a mutation check: revert the 0.2.70 plugin and this file goes red.
"""
from __future__ import annotations

import base64

import pytest

from fasthtml_desktop import Application
from fasthtml_desktop.plugins import SigningPlugin
from fasthtml_desktop.settings import Settings
from fasthtml_desktop.update import signing as signing_mod


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(
        '[project]\nname="SG"\nslug="sgt"\nversion="1.0.0"\n'
        'identifier="com.x.sgt"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n',
        encoding="utf-8",
    )
    return Settings.load(p)


@pytest.fixture
def app(settings):
    return Application(settings, plugins=[SigningPlugin()])


def _call(app, method, params=None):
    return app.bridge.call(method, params)


CRYPTO_AVAILABLE = signing_mod.is_available()
needs_crypto = pytest.mark.skipif(not CRYPTO_AVAILABLE,
                                   reason="cryptography 未安装（可选依赖 signing）")


# --- happy paths -----------------------------------------------------------------

@needs_crypto
def test_generate_and_sign_verify_round_trip(app):
    gen = _call(app, "signing.generateKeypair")
    assert gen["ok"], gen
    private_key, public_key = gen["data"]["privateKey"], gen["data"]["publicKey"]
    assert private_key and public_key and private_key != public_key

    signed = _call(app, "signing.sign",
                   {"privateKey": private_key, "message": "hello artifact"})
    assert signed["ok"], signed
    signature = signed["data"]["signature"]
    assert len(signature) == 128 and all(c in "0123456789abcdef" for c in signature)

    verified = _call(app, "signing.verify",
                     {"publicKey": public_key, "message": "hello artifact",
                      "signature": signature})
    assert verified["data"] == {"valid": True}, verified


@needs_crypto
def test_tampered_message_verifies_false(app):
    keys = _call(app, "signing.generateKeypair")["data"]
    sig = _call(app, "signing.sign",
                {"privateKey": keys["privateKey"], "message": "original"})["data"]["signature"]
    res = _call(app, "signing.verify",
                {"publicKey": keys["publicKey"], "message": "tampered",
                 "signature": sig})
    assert res["ok"] and res["data"] == {"valid": False}, res


@needs_crypto
def test_wrong_signature_verifies_false_not_an_error(app):
    keys = _call(app, "signing.generateKeypair")["data"]
    res = _call(app, "signing.verify",
                {"publicKey": keys["publicKey"], "message": "x",
                 "signature": "00" * 64})
    assert res["ok"] and res["data"] == {"valid": False}, res


@needs_crypto
def test_b64_round_trip_carries_non_utf8_bytes(app):
    """Binary messages travel as base64 — exact bytes, no lossy text decode."""
    keys = _call(app, "signing.generateKeypair")["data"]
    payload = b"\x00\xff\xfe binary \x80"
    sig = _call(app, "signing.signB64",
                {"privateKey": keys["privateKey"],
                 "messageB64": base64.b64encode(payload).decode()})["data"]["signature"]
    res = _call(app, "signing.verifyB64",
                {"publicKey": keys["publicKey"],
                 "messageB64": base64.b64encode(payload).decode(),
                 "signature": sig})
    assert res["data"] == {"valid": True}, res


@needs_crypto
def test_signatures_agree_with_the_primitives_directly(app):
    """The plugin must not re-implement: its signatures verify via signing.verify."""
    keys = _call(app, "signing.generateKeypair")["data"]
    sig = _call(app, "signing.sign",
                {"privateKey": keys["privateKey"], "message": "cross-check"})["data"]["signature"]
    assert signing_mod.verify(keys["publicKey"], b"cross-check", sig) is True


# --- capability / missing backend ---------------------------------------------------------

def test_capability_reports_availability(app):
    cap = _call(app, "signing.capability")
    assert cap["ok"], cap
    assert cap["data"]["available"] is CRYPTO_AVAILABLE
    assert cap["data"]["backend"] == ("cryptography" if CRYPTO_AVAILABLE else "")


def test_missing_backend_is_diagnosable(app, monkeypatch):
    monkeypatch.setattr(signing_mod, "is_available", lambda: False)
    cap = _call(app, "signing.capability")
    assert cap["data"]["available"] is False, cap

    res = _call(app, "signing.generateKeypair")
    assert res["ok"] is False and res["error"]["code"] == "SIGNING_BACKEND_MISSING", res
    assert "signing" in res["error"]["message"], res["error"]   # names the extra

    res2 = _call(app, "signing.sign", {"privateKey": "k", "message": "m"})
    assert res2["ok"] is False and res2["error"]["code"] == "SIGNING_BACKEND_MISSING", res2


# --- validation ------------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [None, "", "   ", 42])
def test_bad_private_key_is_invalid_params(app, bad):
    res = _call(app, "signing.sign", {"privateKey": bad, "message": "m"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "privateKey" in res["error"]["message"], res["error"]


def test_bad_key_material_is_invalid_params_not_internal(app):
    res = _call(app, "signing.sign", {"privateKey": "not-a-real-key", "message": "m"})
    assert res["ok"] is False, res
    assert res["error"]["code"] == "INVALID_PARAMS", res["error"]


def test_message_must_be_text_for_sign(app):
    res = _call(app, "signing.sign", {"privateKey": "k", "message": 42})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "message" in res["error"]["message"] and "signB64" in res["error"]["message"], res["error"]


def test_bad_base64_is_invalid_params(app):
    res = _call(app, "signing.signB64",
                {"privateKey": "k", "messageB64": "!!! not base64 !!!"})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "messageB64" in res["error"]["message"], res["error"]


def test_bad_signature_field_is_invalid_params(app):
    res = _call(app, "signing.verify",
                {"publicKey": "k", "message": "m", "signature": ""})
    assert res["ok"] is False and res["error"]["code"] == "INVALID_PARAMS", res
    assert "signature" in res["error"]["message"], res["error"]


# --- gating --------------------------------------------------------------------------------------

def test_plugin_is_gated_by_core_api(settings):
    app = Application(settings, plugins=[SigningPlugin()], core_api=[])
    res = app.bridge.call("signing.sign", {"privateKey": "k", "message": "m"})
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res


def test_plugin_granted_by_core_api(settings):
    app = Application(settings, plugins=[SigningPlugin()], core_api=["signing"])
    assert app.bridge.call("signing.capability")["ok"] is True


def test_per_window_narrowing_hides_the_plugin(settings):
    app = Application(settings, plugins=[SigningPlugin()])
    app.open_window(object(), label="webview-2")
    app._capability_registry.register("webview-2", {"storage"})
    res = app.bridge.call("signing.capability", window="webview-2")
    assert res["ok"] is False and res["error"]["code"] == "METHOD_NOT_FOUND", res
    assert app.bridge.call("signing.capability", window="main")["ok"] is True


def test_plugin_exposes_all_six_commands(settings):
    app = Application(settings, plugins=[SigningPlugin()])
    assert "signing" in app.plugin_names
    assert {
        "signing.capability", "signing.generateKeypair", "signing.sign",
        "signing.verify", "signing.signB64", "signing.verifyB64",
    } <= set(app.bridge.methods)


def test_exported_from_plugins_package():
    from fasthtml_desktop.plugins import SigningPlugin as Exported
    assert Exported is SigningPlugin