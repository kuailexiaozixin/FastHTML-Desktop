"""0.2.16 — update-check diagnostics: local vs server version + malformed release.

Two diagnostic defects found in 0.2.15 and earlier:

1. `check()` caught InvalidVersion from compare_versions() and ALWAYS
   reported "服务端版本号格式不正确" — even when the malformed version was the
   LOCAL forge.toml project.version. The user was pointed at the server while
   the bug was in their own config.

2. `_get_release()` used `payload.get("tag_name") or payload["name"]` — a
   KeyError when a release response has neither (draft/prerelease variants),
   swallowed by the outer except and reported as "连接更新服务器失败: 'name'"
   (a network failure) for what was actually a malformed response.

0.2.16:
  - check() validates each side independently and names the culprit.
  - _get_release() returns a clear "响应缺少版本字段" instead of KeyError-ing.

Each test is a mutation check: revert the 0.2.16 fix in
update/application_update.py and this file goes red.
"""
from __future__ import annotations

import types

import pytest

from fasthtml_desktop.update.application_update import ApplicationUpdater


def _settings(tmp_path, version="1.0.0"):
    s = types.SimpleNamespace()
    s.download_dir = tmp_path / "downloads"
    s.project = types.SimpleNamespace(name="App", version=version, slug="app")
    s.application_update = types.SimpleNamespace(
        enabled=True, release_url="https://api.github.com/repos/o/r/releases/latest")
    return s


def _updater(tmp_path, version="1.0.0"):
    return ApplicationUpdater(_settings(tmp_path, version), lambda _v: None)


# --- 1. _get_release must not KeyError on a version-less payload --------------

def test_get_release_missing_version_fields_is_diagnosable(tmp_path, monkeypatch):
    import fasthtml_desktop.update.application_update as au_mod

    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"assets": []}  # neither tag_name nor name

    class _Httpx:
        @staticmethod
        def get(*a, **k):
            return _Resp()

    monkeypatch.setattr(au_mod.httpx, "get", _Httpx.get)
    out = _updater(tmp_path)._get_release()
    assert out["status"] is False, out
    assert "版本字段" in out["msg"] or "tag_name" in out["msg"], out


# --- 2. check() must blame the LOCAL version when it is the bad one ----------

def test_check_blames_local_bad_version(tmp_path, monkeypatch):
    import fasthtml_desktop.update.application_update as au_mod

    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"tag_name": "2.0.0", "assets": [], "body": ""}

    monkeypatch.setattr(au_mod.httpx, "get", lambda *a, **k: _Resp())
    out = _updater(tmp_path, version="not-a-version").check()
    assert out["code"] == -1, out
    assert "本地" in out["msg"], out


def test_check_blames_server_bad_version(tmp_path, monkeypatch):
    import fasthtml_desktop.update.application_update as au_mod

    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"tag_name": "garbage.1", "assets": [], "body": ""}

    monkeypatch.setattr(au_mod.httpx, "get", lambda *a, **k: _Resp())
    out = _updater(tmp_path, version="1.0.0").check()
    assert out["code"] == -1, out
    assert "服务端" in out["msg"], out


def test_check_reports_update_available(tmp_path, monkeypatch):
    """A clean check still reports the available version (regression)."""
    import fasthtml_desktop.update.application_update as au_mod

    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"tag_name": "2.0.0", "assets": [], "body": ""}

    monkeypatch.setattr(au_mod.httpx, "get", lambda *a, **k: _Resp())
    out = _updater(tmp_path, version="1.0.0").check()
    assert out["code"] == 0 and "2.0.0" in out["msg"], out


def test_check_reports_up_to_date(tmp_path, monkeypatch):
    """When the server version is not newer, check() reports up-to-date."""
    import fasthtml_desktop.update.application_update as au_mod

    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"tag_name": "1.0.0", "assets": [], "body": ""}

    monkeypatch.setattr(au_mod.httpx, "get", lambda *a, **k: _Resp())
    out = _updater(tmp_path, version="1.0.0").check()
    assert out["code"] == 1, out
    assert "已是最新" in out["msg"], out


def test_check_malformed_release_is_not_a_connection_error(tmp_path, monkeypatch):
    """A version-less release response must not be reported as a network failure."""
    import fasthtml_desktop.update.application_update as au_mod

    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"assets": []}

    monkeypatch.setattr(au_mod.httpx, "get", lambda *a, **k: _Resp())
    out = _updater(tmp_path).check()
    assert out["code"] == -1, out
    assert "连接更新服务器失败" not in out["msg"], out
    assert "版本字段" in out["msg"] or "tag_name" in out["msg"], out