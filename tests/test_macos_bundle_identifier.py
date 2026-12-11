"""0.2.38 — create_entry must validate the `identifier` it embeds in the plist.

0.2.0 added the `identifier` parameter to namespace CFBundleIdentifier, but the
value was interpolated into Info.plist's XML text verbatim:

    <string>{identifier}.{slug}</string>

An identifier containing `&` or `<` therefore produced a MALFORMED plist
("&y;" parses as an XML entity), after which macOS cannot read the bundle at
all. `name` was validated back in 0.2.2; this parameter was not.

0.2.38 rejects an identifier that is empty, whitespace-padded, contains a
control character, or contains any of `& < > " '` — the XML special set.

Each test is a mutation check: revert the 0.2.38 fix in desktop/entries.py and
this file goes red.
"""
from __future__ import annotations

import re
from pathlib import Path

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


@pytest.mark.parametrize("bad", [
    "com.x&y", "com.x<y>", 'com.x"y', "com.x'y", "", "   ", " com.example ",
    "com.x\ny", "com.x\0y",
])
def test_rejects_malformed_identifier(apps, bad):
    with pytest.raises(ValueError, match="identifier|XML|非法"):
        entries.create_entry("My App", "/usr/bin/app", identifier=bad)
    assert not (apps / "My App.app").exists(), "no bundle may be written"


def test_rejects_path_traversal_identifier(apps):
    with pytest.raises(ValueError):
        entries.create_entry("My App", "/usr/bin/app", identifier="../evil")


def test_valid_identifier_writes_wellformed_plist(apps):
    """A legal identifier produces a parseable plist with the namespaced id."""
    import xml.etree.ElementTree as ET

    p = entries.create_entry("My App", "/usr/bin/app", identifier="com.example")
    plist = (p / "Contents" / "Info.plist").read_text(encoding="utf-8")
    root = ET.fromstring(plist)          # must PARSE — the core assertion
    keys = {el.text for el in root.iter("key")}
    assert "CFBundleIdentifier" in keys, keys
    values = {el.text for el in root.iter("string")}
    assert "com.example.my-app" in values, values
    assert "My App" in values, values


def test_default_identifier_still_works(apps):
    """The default identifier keeps the documented namespace (regression)."""
    import xml.etree.ElementTree as ET

    p = entries.create_entry("My App", "/usr/bin/app")
    plist = (p / "Contents" / "Info.plist").read_text(encoding="utf-8")
    root = ET.fromstring(plist)
    values = {el.text for el in root.iter("string")}
    assert "com.fasthtml_desktop.my-app" in values, values


def test_unicode_display_name_plist_is_parseable(apps):
    """A non-ASCII display name must still yield a parseable plist (regression)."""
    import xml.etree.ElementTree as ET

    p = entries.create_entry("我的应用", "/usr/bin/app")
    plist = (p / "Contents" / "Info.plist").read_text(encoding="utf-8")
    root = ET.fromstring(plist)
    values = {el.text for el in root.iter("string")}
    assert "我的应用" in values, values
    assert "com.fasthtml_desktop.我的应用" in values, values


def test_name_validation_still_fires_first(apps):
    """0.2.2's name validation is unaffected by the new identifier check."""
    with pytest.raises(ValueError, match="桌面项名称非法"):
        entries.create_entry("../evil", "/usr/bin/app", identifier="com.x&y")