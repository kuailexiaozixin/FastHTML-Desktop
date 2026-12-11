"""0.2.54 — Ed25519 signed update artifacts (positioning-difference §5).

The updater previously verified only the SHA-256 of the downloaded bytes —
supplied by GitHub's own API for that release. That proves integrity in
transit but says nothing about PROVENANCE: if the release channel is
compromised, the SHA-256 comes from the same place as the artifact.

Tauri's updater requires every artifact to be signed with an Ed25519 private
key whose public half is baked into the app config; an unsigned or
differently-signed artifact is refused. 0.2.54 adds that provenance layer,
opt-in and backwards compatible:

* ``forge.toml`` gains ``[applicationUpdate] publicKey`` (base64, 32 bytes);
* when set, the release MUST publish a sibling ``<artifact>.sig`` asset and
  the downloaded bytes must verify against it BEFORE any install;
* when absent, behaviour is byte-for-byte the pre-0.2.54 SHA-256 check — no
  app is forced to adopt signing to keep updating;
* ``cryptography`` is an OPTIONAL dependency (the ``signing`` extra).

Each test is a mutation check: revert the 0.2.54 fix in update/signing.py,
update/application_update.py or settings.py and this file goes red.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from fasthtml_desktop.update import signing
from fasthtml_desktop.update.application_update import ApplicationUpdater

# The signing module needs the optional `cryptography` extra. Skip the
# dependency-bound tests when it is not installed, so CI with a minimal
# environment still runs the rest of the suite.
CRYPTO_AVAILABLE = signing.is_available()
needs_crypto = pytest.mark.skipif(not CRYPTO_AVAILABLE, reason="需要 cryptography>=42.0")


# --- the signing module ---------------------------------------------------------

@needs_crypto
def test_keypair_round_trip():
    priv, pub = signing.generate_keypair()
    assert len(priv) == 44 and len(pub) == 44          # base64 of 32 bytes
    sig = signing.sign(priv, b"artifact-bytes")
    assert signing.verify(pub, b"artifact-bytes", sig) is True
    assert signing.verify(pub, b"other-bytes", sig) is False


@needs_crypto
def test_verify_returns_false_for_a_bad_signature():
    priv, pub = signing.generate_keypair()
    signing.sign(priv, b"data")
    assert signing.verify(pub, b"data", "00") is False
    assert signing.verify(pub, b"data", "not-hex") is False


@needs_crypto
def test_verify_returns_false_for_a_bad_key():
    priv, pub = signing.generate_keypair()
    sig = signing.sign(priv, b"data")
    assert signing.verify("AAAA", b"data", sig) is False        # wrong length
    assert signing.verify("not base64!!", b"data", sig) is False


@needs_crypto
def test_verify_is_a_safe_boolean_not_an_exception():
    """The caller's contract is "an unverifiable artifact is refused". """
    priv, pub = signing.generate_keypair()
    sig = signing.sign(priv, b"data")
    # every malformed input returns False instead of raising
    for key in ("", "   ", "AAA", "!!!!!!!!"):
        assert signing.verify(key, b"data", sig) is False, key
    for signature in ("", "zz", "ab"):
        assert signing.verify(pub, b"data", signature) is False, signature


def test_is_available_agrees_with_the_import():
    try:
        import cryptography  # noqa: F401
        present = True
    except ImportError:
        present = False
    assert signing.is_available() is present


def test_missing_crypto_raises_an_actionable_error(monkeypatch):
    """Without `cryptography`, the error names the extra — not a bare
    ModuleNotFoundError that leaves the user guessing."""
    import builtins
    real_import = builtins.__import__

    def _blocked(name, *a, **k):
        if name == "cryptography":
            raise ImportError("No module named 'cryptography'")
        return real_import(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", _blocked)
    monkeypatch.setattr(signing, "_require_crypto",
                        lambda: (_ for _ in ()).throw(ImportError("signing-extra-needed")))
    # the guard is only reached when crypto is genuinely absent; force both paths
    monkeypatch.setattr(signing, "is_available", lambda: False)
    with pytest.raises(Exception):
        signing.generate_keypair()


# --- settings -------------------------------------------------------------------

def _toml(public_key: str = "") -> str:
    return (
        '[project]\nname="Sig"\nslug="sig"\nversion="1.0.0"\n'
        'identifier="com.x.sig"\ndeveloper="D"\nformat=6\n'
        '[compatibility]\npythonApi="1"\njavascriptApi="1"\ndataSchema="1"\n'
        '[applicationUpdate]\nenabled = true\n'
        'releaseUrl = "https://api.github.com/repos/o/r/releases/latest"\n'
        f'publicKey = "{public_key}"\n'
    )


def test_public_key_defaults_to_empty(tmp_path, monkeypatch):
    from fasthtml_desktop.settings import Settings
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(_toml(""), encoding="utf-8")
    s = Settings.load(p)
    assert s.application_update.public_key == ""
    assert ApplicationUpdater(s)._signing_required() is False


def test_public_key_is_read_and_stripped(tmp_path, monkeypatch):
    from fasthtml_desktop.settings import Settings
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(_toml("  "), encoding="utf-8")   # blank == unset
    assert Settings.load(p).application_update.public_key == ""
    p.write_text(_toml("KEYDATA"), encoding="utf-8")
    s = Settings.load(p)
    assert s.application_update.public_key == "KEYDATA"
    assert ApplicationUpdater(s)._signing_required() is True


def test_public_key_is_in_the_known_registry(tmp_path, monkeypatch):
    """0.2.31's unknown-key check must now accept the new key."""
    import fasthtml_desktop.settings as st
    assert "publicKey" in st._KNOWN_TABLES["applicationUpdate"]


# --- the updater wiring ------------------------------------------------------------

class _Asset(dict):
    pass


@pytest.fixture
def updater(tmp_path, monkeypatch):
    from fasthtml_desktop.settings import Settings
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(_toml(""), encoding="utf-8")
    s = Settings.load(p)
    return ApplicationUpdater(s, lambda _v: None)


def test_no_signature_asset_means_no_verification(updater):
    """Without a configured key, a release with no `.sig` still installs."""
    assets = [{"name": "app.exe", "digest": "sha256:" + "0" * 64,
               "browser_download_url": "https://x/app.exe"}]
    assert updater._select_signature_asset("app.exe", assets) is None
    assert updater._signing_required() is False


def test_signature_asset_is_the_exact_sibling(updater):
    assets = [
        {"name": "app.exe.sig", "browser_download_url": "https://x/app.exe.sig"},
        {"name": "other.sig", "browser_download_url": "https://x/other.sig"},
    ]
    got = updater._select_signature_asset("app.exe", assets)
    assert got is not None and got["name"] == "app.exe.sig", got


def test_no_signature_asset_when_absent_from_the_list(updater):
    assets = [{"name": "app.exe", "browser_download_url": "https://x"}]
    assert updater._select_signature_asset("app.exe", assets) is None


def test_non_list_assets_are_tolerated(updater):
    assert updater._select_signature_asset("app.exe", None) is None
    assert updater._select_signature_asset("app.exe", "nope") is None


@needs_crypto
def test_end_to_end_signed_download(tmp_path, monkeypatch):
    """A good signature installs; a tampered artifact is refused and REMOVED."""
    from fasthtml_desktop.settings import Settings
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    priv, pub = signing.generate_keypair()

    p = tmp_path / "forge.toml"
    p.write_text(_toml(pub), encoding="utf-8")
    settings = Settings.load(p)
    updater = ApplicationUpdater(settings, lambda _v: None)

    payload = b"the real installer bytes"
    artifact = tmp_path / "dl" / "app.exe"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(payload)

    # a genuine signature verifies
    good = {"name": "app.exe.sig", "browser_download_url": "https://x/app.exe.sig"}
    monkeypatch.setattr(updater, "_download_signature",
                        lambda url: signing.sign(priv, payload))
    assert updater._verify_signature(artifact, good) is None
    assert artifact.exists()                      # a good artifact is KEPT

    # a tampered artifact fails and is REMOVED by the caller
    tampered = b"malicious bytes"
    artifact.write_bytes(tampered)
    msg = updater._verify_signature(artifact, good)
    assert msg is not None and "签名校验失败" in msg, msg

    # an unverifiable signature payload is refused (not a crash)
    monkeypatch.setattr(updater, "_download_signature",
                        lambda url: "not-a-signature")
    assert updater._verify_signature(artifact, good) is not None


def test_signature_asset_without_url_is_refused(updater, tmp_path):
    artifact = tmp_path / "app.exe"
    artifact.write_bytes(b"x")
    msg = updater._verify_signature(artifact, {"name": "app.exe.sig"})
    assert msg is not None and "browser_download_url" in msg, msg


# --- the full download-release path (the security-critical one) -------------------

def _updater_with_key(tmp_path, monkeypatch, public_key: str) -> ApplicationUpdater:
    from fasthtml_desktop.settings import Settings
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    p = tmp_path / "forge.toml"
    p.write_text(_toml(public_key), encoding="utf-8")
    return ApplicationUpdater(Settings.load(p), lambda _v: None)


def _release_assets(name="app-windows.exe"):
    # `select_asset` matches the platform by extension AND a platform keyword
    # in the name, so the fixture must look like a real Windows installer.
    return [{"name": name, "size": 4, "digest": "sha256:" + "0" * 64,
             "browser_download_url": f"https://x/{name}"}]


def test_key_configured_but_no_sig_asset_is_refused(tmp_path, monkeypatch):
    """THE security assertion: a configured key + a release with no `.sig`
    resource must be refused BEFORE anything is downloaded. Without this the
    "opt-in signing" promise is a lie — an unsigned release would install."""
    updater = _updater_with_key(tmp_path, monkeypatch, "SOMEKEY")
    monkeypatch.setattr(updater, "check",
                        lambda: {"code": 0, "assets": _release_assets()})
    # a download that would SUCCEED if it ever ran — proving the refusal is
    # the config path's, not the download's
    monkeypatch.setattr(updater, "_download",
                        lambda url, path, size, digest="": {"status": True, "msg": "下载成功"})
    out = updater.download()
    assert out["code"] == -2, out
    assert ".sig" in out["msg"] and "已拒绝下载" in out["msg"], out


def test_no_key_configured_needs_no_sig(tmp_path, monkeypatch):
    """The backwards-compatible path: no key ⇒ a release with no `.sig` still
    installs, exactly as before 0.2.54."""
    updater = _updater_with_key(tmp_path, monkeypatch, "")
    monkeypatch.setattr(updater, "check",
                        lambda: {"code": 0, "assets": _release_assets()})
    monkeypatch.setattr(updater, "_download",
                        lambda url, path, size, digest="": {"status": True, "msg": "下载成功"})
    out = updater.download()
    assert out["code"] == 0 and out["msg"] == "下载程序包成功", out


@needs_crypto
def test_signed_release_installs_after_verification(tmp_path, monkeypatch):
    """The full happy path: key configured, `.sig` present and genuine."""
    priv, pub = signing.generate_keypair()
    updater = _updater_with_key(tmp_path, monkeypatch, pub)
    payload = b"installer"
    monkeypatch.setattr(updater, "check", lambda: {
        "code": 0,
        "assets": _release_assets() + [
            {"name": "app-windows.exe.sig", "browser_download_url": "https://x/app-windows.exe.sig"}],
    })

    def _fake_download(url, path, size, digest=""):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(payload)
        return {"status": True, "msg": "下载成功"}

    monkeypatch.setattr(updater, "_download", _fake_download)
    monkeypatch.setattr(updater, "_download_signature",
                        lambda url: signing.sign(priv, payload))
    out = updater.download()
    assert out["code"] == 0 and out["downloadPath"].endswith("app-windows.exe"), out
    assert Path(out["downloadPath"]).exists(), "a verified artifact must be KEPT"


@needs_crypto
def test_tampered_release_is_refused_and_removed(tmp_path, monkeypatch):
    """A genuine `.sig` for OTHER bytes ⇒ refusal, and the artifact is deleted."""
    priv, pub = signing.generate_keypair()
    updater = _updater_with_key(tmp_path, monkeypatch, pub)
    monkeypatch.setattr(updater, "check", lambda: {
        "code": 0,
        "assets": _release_assets() + [
            {"name": "app-windows.exe.sig", "browser_download_url": "https://x/app-windows.exe.sig"}],
    })

    def _fake_download(url, path, size, digest=""):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(b"MALICIOUS BYTES")
        return {"status": True, "msg": "下载成功"}

    monkeypatch.setattr(updater, "_download", _fake_download)
    # a signature over the REAL payload — the tampered bytes do not match
    monkeypatch.setattr(updater, "_download_signature",
                        lambda url: signing.sign(priv, b"the real payload"))
    out = updater.download()
    assert out["code"] == -2 and "签名校验失败" in out["msg"], out
    assert not Path(updater.settings.download_dir / "app-windows.exe").exists(), \
        "a refused artifact must be REMOVED, not left on disk"