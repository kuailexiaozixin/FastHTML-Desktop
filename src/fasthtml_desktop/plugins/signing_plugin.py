"""Seventh official plugin: Ed25519 signing (``signing`` namespace).

Before 0.2.70 the signing primitives (``update/signing.py``, 0.2.54) were
reachable only from Python — the update flow used them internally, but an app
implementing its OWN signed-artifact protocol (a custom updater, a document
signer, a license checker) had to re-plumb key handling through a business
``@api_method``.

This plugin exposes the same primitives over the bridge, following 0.2.54's
optional-dependency contract exactly:

    signing.capability                 -> {"available", "backend"}
    signing.generateKeypair            -> {"privateKey", "publicKey"}
    signing.sign      {privateKey, message}          -> {"signature"}  (hex)
    signing.verify    {publicKey, message, signature} -> {"valid": bool}
    signing.signB64   {privateKey, messageB64}        -> {"signature"}
    signing.verifyB64 {publicKey, messageB64, signature} -> {"valid": bool}

* text messages are UTF-8 encoded; the *B64 variants carry arbitrary bytes
  (exact artifacts) as base64 — the two spellings are never conflated;
* a missing ``cryptography`` dependency is ``SIGNING_BACKEND_MISSING`` naming
  the ``[signing]`` extra (the 0.2.54 contract, and 0.2.59's honest-capability
  discipline: ``capability`` and the commands share one probe);
* a malformed key or base64 is ``INVALID_PARAMS`` naming the field — never the
  bridge's generic INTERNAL_ERROR (0.2.35/0.2.57's lesson);
* ``verify`` returning False is a RESULT, not an RPC error (a bad signature is
  data, not a fault).
"""
from __future__ import annotations

import base64
import binascii
from typing import Any, Mapping

from ..bridge import BridgeError
from ..plugin import Plugin
from ..update import signing as _signing

_SIGNING_INSTALL = "pip install 'fasthtml-desktop[signing]'（或 pip install cryptography）"


def _require_str(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise BridgeError("INVALID_PARAMS", f"{field} 必须是非空字符串，得到 {value!r}")
    return value


def _decode_b64(value: Any, field: str) -> bytes:
    text = _require_str(value, field)
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BridgeError(
            "INVALID_PARAMS", f"{field} 必须是合法 base64，得到 {text!r}: {exc}"
        ) from exc


class SigningPlugin(Plugin):
    """Ed25519 key generation, signing, and verification over the bridge."""

    name = "signing"

    def setup(self, app: Any) -> None:
        self._app = app

    def commands(self) -> Mapping[str, Any]:
        return {
            "capability": self._capability,
            "generateKeypair": self._generate_keypair,
            "sign": self._sign,
            "verify": self._verify,
            "signB64": self._sign_b64,
            "verifyB64": self._verify_b64,
        }

    # --- plumbing -------------------------------------------------------------------

    def _available(self) -> bool:
        try:
            return bool(_signing.is_available())
        except Exception:
            return False

    def _require_backend(self) -> None:
        if not self._available():
            raise BridgeError(
                "SIGNING_BACKEND_MISSING",
                f"签名后端不可用（缺 cryptography 可选依赖）：{_SIGNING_INSTALL}",
            )

    # --- commands ---------------------------------------------------------------------

    def _capability(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        available = self._available()
        return {"available": available, "backend": "cryptography" if available else ""}

    def _generate_keypair(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        self._require_backend()
        try:
            private_key, public_key = _signing.generate_keypair()
        except _signing.SigningNotConfigured as exc:
            raise BridgeError(
                "SIGNING_BACKEND_MISSING",
                f"签名后端不可用：{_SIGNING_INSTALL}（{exc}）",
            ) from exc
        return {"privateKey": private_key, "publicKey": public_key}

    def _sign(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        private_key = _require_str(kwargs.get("privateKey", args[0] if args else None), "privateKey")
        message = kwargs.get("message", args[1] if len(args) > 1 else None)
        if not isinstance(message, str):
            raise BridgeError(
                "INVALID_PARAMS", f"message 必须是字符串（二进制消息用 signB64），得到 {message!r}")
        return {"signature": self._sign_bytes(private_key, message.encode("utf-8"))}

    def _sign_b64(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        private_key = _require_str(kwargs.get("privateKey", args[0] if args else None), "privateKey")
        message = _decode_b64(kwargs.get("messageB64", args[1] if len(args) > 1 else None), "messageB64")
        return {"signature": self._sign_bytes(private_key, message)}

    def _sign_bytes(self, private_key: str, message: bytes) -> str:
        self._require_backend()
        try:
            return _signing.sign(private_key, message)
        except _signing.SigningNotConfigured as exc:
            raise BridgeError(
                "SIGNING_BACKEND_MISSING",
                f"签名后端不可用：{_SIGNING_INSTALL}（{exc}）",
            ) from exc
        except _signing.SignatureError as exc:
            raise BridgeError("INVALID_PARAMS", str(exc)) from exc

    def _verify(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        public_key = _require_str(kwargs.get("publicKey", args[0] if args else None), "publicKey")
        message = kwargs.get("message", args[1] if len(args) > 1 else None)
        if not isinstance(message, str):
            raise BridgeError(
                "INVALID_PARAMS", f"message 必须是字符串（二进制消息用 verifyB64），得到 {message!r}")
        signature = _require_str(kwargs.get("signature", args[2] if len(args) > 2 else None), "signature")
        return {"valid": self._verify_bytes(public_key, message.encode("utf-8"), signature)}

    def _verify_b64(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        public_key = _require_str(kwargs.get("publicKey", args[0] if args else None), "publicKey")
        message = _decode_b64(kwargs.get("messageB64", args[1] if len(args) > 1 else None), "messageB64")
        signature = _require_str(kwargs.get("signature", args[2] if len(args) > 2 else None), "signature")
        return {"valid": self._verify_bytes(public_key, message, signature)}

    def _verify_bytes(self, public_key: str, message: bytes, signature: str) -> bool:
        self._require_backend()
        try:
            return bool(_signing.verify(public_key, message, signature))
        except _signing.SigningNotConfigured as exc:
            raise BridgeError(
                "SIGNING_BACKEND_MISSING",
                f"签名后端不可用：{_SIGNING_INSTALL}（{exc}）",
            ) from exc
        except _signing.SignatureError as exc:
            raise BridgeError("INVALID_PARAMS", str(exc)) from exc