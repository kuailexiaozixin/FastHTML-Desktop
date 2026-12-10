"""0.2.7 — installer_path filename safety.

0.2.6 and earlier, installer_path f-stringed settings.project.name /
.version straight into the destination filename. A name containing "/"
points the installer at a non-existent nested directory (root/build/a/...
where "a" is never created), so the downstream os.replace either crashes
("parent dir missing") or silently writes to an unexpected nested path on
Windows. 0.2.7 rejects any name/version containing "/" or the Windows-
reserved characters : " < > | ? * (and NUL) BEFORE returning the path.

Each test is a mutation check: revert the 0.2.7 guard in pkg/installer.py
and this file goes red.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from fasthtml_desktop.pkg.installer import installer_path, PackagingError


def _s(name="Demo", version="1.0.0"):
    class _Proj:
        pass
    p = _Proj()
    p.name = name
    p.version = version
    class _S:
        pass
    s = _S()
    s.project = p
    return s


def test_installer_path_rejects_slash_in_name(tmp_path):
    """A '/' in name would create a non-existent nested dir -> reject."""
    with pytest.raises(PackagingError, match="name|非法文件名"):
        installer_path(tmp_path, _s(name="a/b"), "Windows")


def test_installer_path_rejects_windows_reserved_chars_in_name(tmp_path):
    for bad in ('a:b', 'a"b', "a<b", "a>b", "a|b", "a?b", "a*b", "a\x00b"):
        with pytest.raises(PackagingError, match="name|非法文件名"):
            installer_path(tmp_path, _s(name=bad), "Windows")


def test_installer_path_rejects_slash_in_version(tmp_path):
    with pytest.raises(PackagingError, match="version|非法文件名"):
        installer_path(tmp_path, _s(version="1.0/1"), "Windows")


def test_installer_path_accepts_legal_name_version(tmp_path):
    """Legal names keep working (regression guard against over-blocking)."""
    p = installer_path(tmp_path, _s(name="My App", version="1.0.0"), "Windows")
    assert p.name == "My App-V1.0.0_Windows.exe"
    # A name with a dot/underscore/hyphen (legal filename chars) is fine.
    p2 = installer_path(tmp_path, _s(name="my.app_2", version="2.0"), "Linux")
    assert p2.name == "my.app_2-V2.0_Linux.deb"


def test_installer_path_legal_on_all_three_platforms(tmp_path):
    for system, suffix in (("Darwin", "macOS.dmg"), ("Windows", "Windows.exe"), ("Linux", "Linux.deb")):
        p = installer_path(tmp_path, _s(name="Demo", version="1.0"), system)
        assert p.name.endswith(suffix), p.name
