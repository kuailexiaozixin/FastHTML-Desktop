"""License compliance contract: MIT code vendored into an AGPL repo must carry
the upstream MIT notice. Prove the notice file exists and covers the vendored
modules.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_third_party_notices_exists():
    assert (ROOT / "THIRD_PARTY_NOTICES.md").exists()


def test_notice_includes_wesktop_mit_full_text():
    txt = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for phrase in ("MIT License", "Copyright (c) 2026 smm-h", "kuailexiaozixin/wesktop"):
        assert phrase in txt


def test_notice_mentions_builtin_tool_modules():
    txt = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    assert "mcp_tools" in txt and "sdui.py" in txt and "entries.py" in txt
