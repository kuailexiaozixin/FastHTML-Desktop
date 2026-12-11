"""Ed25519 signing for update artifacts (Tauri updater parity).

**The trust-model gap this closes (positioning difference §5 in
docs/TAURI-BENCHMARK.md).**

Tauri's updater requires every update artifact to be **signed with an Ed25519
private key whose public half is baked into the app's config**. An unsigned —
or differently-signed — artifact is refused before it is ever written to disk.
That means a compromised release channel (a malicious tag, a renamed asset, a
mirror) cannot install anything, because the signature does not verify against
the published public key.

FastHTML-Desktop's updater previously verified only the **SHA-256 of the
downloaded bytes**, supplied by GitHub's own API for that release. That proves
*integrity in transit* but says nothing about *provenance*: if the release
channel is compromised, the SHA-256 comes from the same place as the artifact.

0.2.54 adds the provenance layer, opt-in and backwards compatible:

* ``forge.toml`` gains ``[applicationUpdate] publicKey = "<base64>"``;
* when set, the updater requires a sibling ``<artifact>.sig`` asset on the
  release and verifies the downloaded bytes against it **before** installing;
* when absent, behaviour is byte-for-byte the 0.2.15 SHA-256 check — no app
  is forced to adopt signing to keep updating.

``cryptography`` is an OPTIONAL dependency (the ``signing`` extra): the import
fails with a message naming the extra, not a raw ``ModuleNotFoundError``.
"""
from __future__ import annotations

import base64
from typing import Any, Optional

__all__ = [
    "generate_keypair",
    "sign",
    "verify",
    "is_available",
    "SigningNotConfigured",
    "SignatureError",
]


class SignatureError(Exception):
    """A signature failed to verify, or the payload/key is malformed."""


class SigningNotConfigured(Exception):
    """The app has no configured public key, so no signature was expected."""


def is_available() -> bool:
    """Whether the optional ``cryptography`` dependency is importable."""
    try:
        import cryptography  # noqa: F401
    except ImportError:
        return False
    return True


def _require_crypto() -> Any:
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,
            Ed25519PublicKey,
        )
    except ImportError as exc:  # pragma: no cover - env dependent
        raise ImportError(
            "更新制品签名需要可选依赖 `cryptography`："
            "pip install 'fasthtml-desktop[signing]'（或 pip install cryptography>=42.0）"
        ) from exc
    return Ed25519PrivateKey, Ed25519PublicKey


def _load_private(key_b64: str) -> Any:
    Ed25519PrivateKey, _ = _require_crypto()
    try:
        raw = base64.b64decode(key_b64, validate=True)
    except Exception as exc:
        raise SignatureError(f"私钥不是合法 base64: {exc}") from exc
    if len(raw) != 32:
        raise SignatureError(f"Ed25519 私钥必须是 32 字节，得到 {len(raw)} 字节")
    return Ed25519PrivateKey.from_private_bytes(raw)


def _load_public(key_b64: str) -> Any:
    Ed25519PrivateKey, Ed25519PublicKey = _require_crypto()
    try:
        raw = base64.b64decode(key_b64, validate=True)
    except Exception as exc:
        raise SignatureError(f"公钥不是合法 base64: {exc}") from exc
    if len(raw) != 32:
        raise SignatureError(f"Ed25519 公钥必须是 32 字节，得到 {len(raw)} 字节")
    return Ed25519PublicKey.from_public_bytes(raw)


def generate_keypair() -> tuple[str, str]:
    """Generate an Ed25519 keypair as ``(private_b64, public_b64)``.

    Keep the private key in your release CI secrets; put the PUBLIC half in
    ``forge.toml``'s ``[applicationUpdate] publicKey``. Losing the private key
    means no one can ever sign a new release again — there is deliberately no
    recovery path, exactly as with Tauri.
    """
    Ed25519PrivateKey, _ = _require_crypto()
    key = Ed25519PrivateKey.generate()
    private_b64 = base64.b64encode(key.private_bytes_raw()).decode("ascii")
    public_b64 = base64.b64encode(key.public_key().public_bytes_raw()).decode("ascii")
    return private_b64, public_b64


def sign(private_key_b64: str, message: bytes) -> str:
    """Sign *message* bytes with the base64 Ed25519 private key; return hex."""
    key = _load_private(private_key_b64)
    return key.sign(message).hex()


def verify(public_key_b64: str, message: bytes, signature_hex: str) -> bool:
    """Whether *message* was signed by the private half of *public_key_b64*.

    Returns ``False`` (never raises) for a malformed key or a malformed
    signature — the caller's contract is "an unverifiable artifact is refused",
    not "tell me why it is malformed".
    """
    try:
        key = _load_public(public_key_b64)
        raw = bytes.fromhex(signature_hex.strip())
    except Exception:
        return False
    try:
        key.verify(raw, message)
        return True
    except Exception:
        return False