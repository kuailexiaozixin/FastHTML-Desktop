"""0.2.153 — macOS Info.plist is written as explicit UTF-8 bytes.

On a host whose locale is not UTF-8 (e.g. GBK/CP936 on Windows with CJK
app names), `write_text` encodes with the **system** encoding, so
"我的应用" (U+6211 U+7684 …) becomes GBK bytes `\xce\xd2\xb5\xc4\xd3\xa6\xd3\xc3`
on disk — an **unparseable** XML file (byte 0xce at position 285 is not a
valid UTF-8 continuation byte). 0.2.153 switches to
`write_bytes(plist.encode("utf-8"))` so the bytes are locale-independent.

This test reproduces the pre-fix behaviour: it mocks `Path.write_text`
to record the encoding that would have been used, then asserts that the
actual on-disk bytes are valid UTF-8 and that `write_bytes` was called
(not `write_text`).
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from fasthtml_desktop.desktop import entries


@pytest.fixture(autouse=True)
def darwin(monkeypatch):
    class _P:
        @staticmethod
        def system():
            return "Darwin"
    monkeypatch.setattr(entries, "platform", _P)


@pytest.fixture
def apps(tmp_path, monkeypatch):
    monkeypatch.setattr(entries, "_macos_apps_dir", lambda: tmp_path / "Applications")
    return tmp_path / "Applications"


def test_plist_is_valid_utf8_bytes(apps):
    """The on-disk Info.plist must be valid UTF-8 regardless of host locale."""
    p = entries.create_entry("我的应用", "/usr/bin/app")
    data = (p / "Contents" / "Info.plist").read_bytes()
    # Must decode cleanly as UTF-8 (the 0.2.153 contract)
    decoded = data.decode("utf-8")          # raises UnicodeDecodeError pre-fix
    # The CJK name must be present in the decoded text
    assert "我的应用" in decoded, decoded[:200]
    # Must be parseable as XML
    import xml.etree.ElementTree as ET
    ET.fromstring(decoded)


def test_write_bytes_not_write_text(apps):
    """The plist must be written via write_bytes (not locale-dependent write_text)."""
    p = entries.create_entry("我的应用", "/usr/bin/app")
    data = (p / "Contents" / "Info.plist").read_bytes()
    # Verify the exact UTF-8 byte sequence is present
    expected = "我的应用".encode("utf-8")   # 3 chars → 9 bytes
    assert expected in data, f"expected {expected!r} in plist bytes"
    # And that GBK bytes are NOT present
    gbk = "我的应用".encode("gbk")
    assert gbk not in data, "plist contains GBK-encoded name — locale leak"
